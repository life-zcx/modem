import logging
import asyncio
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
from telegram.request import HTTPXRequest

logger = logging.getLogger(__name__)

class RouterBot:
    def __init__(self, token, router_client, authorized_chat_id):
        # Добавляем увеличенные таймауты для работы на плохом интернете
        request = HTTPXRequest(connect_timeout=20, read_timeout=30)
        self.app = ApplicationBuilder().token(token).request(request).build()
        self.router = router_client
        self.chat_id = int(authorized_chat_id)

    def is_authorized(self, update: Update):
        return update.effective_chat.id == self.chat_id

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self.is_authorized(update): return
        text = (
            "🤖 **Router Management Bot**\n\n"
            "Команды:\n"
            "/status - Проверить состояние\n"
            "/reboot - Перезагрузить роутер\n"
            "/gueston - Включить Гостевой WiFi\n"
            "/guestoff - Выключить Гостевой WiFi\n"
            "/speed - Тест скорости интернета\n"
        )
        await update.message.reply_text(text, parse_mode='Markdown')

    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self.is_authorized(update): return
        
        status = self.router.get_status()
        signal_details = self.router.get_signal_details()
        traffic = self.router.get_traffic_stats()
        devices = self.router.get_connected_devices()
        
        if not status:
            await update.message.reply_text("❌ Не удалось связаться с роутером.")
            return

        conn_status = "✅ В сети" if status.get('ConnectionStatus') == '901' else "❌ Оффлайн"
        signal_level = status.get('SignalIcon', 'N/A')
        
        msg = f"📊 **Статус Роутера**:\n"
        msg += f"• Связь: {conn_status}\n"
        msg += f"• Сигнал: {signal_level}/5\n"

        if signal_details:
            try:
                rsrp = int(str(signal_details.get('rsrp', '0')).replace('dBm', '').strip())
                sinr = int(str(signal_details.get('sinr', '0')).replace('dB', '').strip())
                
                # Оценка RSRP
                if rsrp >= -80: rsrp_text = "Отличный"
                elif rsrp >= -90: rsrp_text = "Хороший"
                elif rsrp >= -105: rsrp_text = "Средний"
                else: rsrp_text = "Слабый"
                
                # Оценка SINR
                if sinr >= 20: sinr_text = "Летает"
                elif sinr >= 10: sinr_text = "Стабильно"
                elif sinr >= 3: sinr_text = "Норм"
                else: sinr_text = "Будет тупить"
                
                msg += f"• Сила (RSRP): `{rsrp} dBm` ({rsrp_text})\n"
                msg += f"• Чистота (SINR): `{sinr} dB` ({sinr_text})\n"
            except:
                pass

        if traffic:
            down = int(traffic.get('CurrentMonthDownload') or traffic.get('TotalDownload') or 0)
            up = int(traffic.get('CurrentMonthUpload') or traffic.get('TotalUpload') or 0)
            total_gb = (down + up) / (1024**3)
            msg += f"• Использовано: `{total_gb:.2f} GB`\n"

        connected_count = len(devices) if isinstance(devices, list) else 0
        msg += f"• Устройств онлайн: `{connected_count}`\n"
        
        if connected_count > 0:
            msg += "\n📱 **Подключены:**\n"
            for h in devices[:7]:
                name = h.get('HostName') or h.get('Host') or 'Unknown'
                msg += f"  - {name}\n"
            if connected_count > 7:
                msg += f"  ... и еще {connected_count-7}\n"

        await update.message.reply_text(msg, parse_mode='Markdown')

    async def reboot(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self.is_authorized(update): return
        await update.message.reply_text("🔄 Отправляю команду на перезагрузку...")
        self.router.reboot()

    async def guest_toggle(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self.is_authorized(update): return
        cmd = update.message.text
        enable = "gueston" in cmd
        
        message = await update.message.reply_text("⌛ Применяю настройки Wi-Fi...")
        res = self.router.set_guest_wifi(enable)
        
        state = "ВКЛЮЧЕН" if enable else "ВЫКЛЮЧЕН"
        if res:
            await message.edit_text(f"✅ Гостевой Wi-Fi теперь **{state}**.")
        else:
            await message.edit_text("❌ Ошибка при переключении гостевого Wi-Fi.")

    async def speed_test(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self.is_authorized(update): return
        
        message = await update.message.reply_text("⚡️ Запускаю тест скорости... (30-40 сек)")
        
        try:
            import speedtest
            def run_test():
                st = speedtest.Speedtest()
                st.get_best_server()
                download = st.download() / 1_000_000
                upload = st.upload() / 1_000_000
                ping = st.results.ping
                return download, upload, ping

            download, upload, ping = await asyncio.to_thread(run_test)
            
            text = (
                f"📊 **Результаты теста:**\n\n"
                f"📥 Download: `{download:.2f} Mbps`\n"
                f"📤 Upload: `{upload:.2f} Mbps`\n"
                f"⏱ Пинг: `{ping:.2f} ms`"
            )
            await message.edit_text(text, parse_mode='Markdown')
        except Exception as e:
            logger.error(f"Speedtest failed: {e}")
            await message.edit_text("❌ Ошибка теста скорости.")

    async def debug_info(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self.is_authorized(update): return
        await update.message.reply_text("🔍 Сбор данных...")
        # ... затычка или реализация ...

    async def setup(self):
        self.app.add_handler(CommandHandler("start", self.start))
        self.app.add_handler(CommandHandler("status", self.status))
        self.app.add_handler(CommandHandler("reboot", self.reboot))
        self.app.add_handler(CommandHandler("gueston", self.guest_toggle))
        self.app.add_handler(CommandHandler("guestoff", self.guest_toggle))
        self.app.add_handler(CommandHandler("speed", self.speed_test))
        self.app.add_handler(CommandHandler("debug", self.debug_info))
        
        await self.app.initialize()
        await self.app.start()
        await self.app.updater.start_polling()
        logger.info("Bot started and polling")
