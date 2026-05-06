import asyncio
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class RouterMonitor:
    def __init__(self, router_client, bot, chat_id, traffic_limit_gb=None):
        self.router = router_client
        self.bot = bot
        self.chat_id = chat_id
        self.traffic_limit_gb = traffic_limit_gb
        self.last_status = True # Assume online
        self.notified_traffic = False
        self.fail_count = 0
        self.known_macs = set()
        self.first_run = True

    async def check_devices(self):
        """Checks for new devices and notifies."""
        hosts = self.router.get_connected_devices()
        if not hosts:
            return

        current_macs = {h.get('MacAddress') for h in hosts if str(h.get('Active')) == '1' and h.get('MacAddress')}
        logger.debug(f"Current active MACs: {current_macs}")
        
        if not self.first_run:
            new_macs = current_macs - self.known_macs
            if new_macs:
                logger.info(f"Detected {len(new_macs)} new devices")
            for mac in new_macs:
                # Find device info for this MAC
                device = next((h for h in hosts if h.get('MacAddress') == mac), {})
                name = device.get('HostName', 'Неизвестное устройство')
                ip = device.get('IpAddress', 'No IP')
                msg = f"📱 **Новое подключение к Wi-Fi!**\n- Имя: {name}\n- IP: {ip}\n- MAC: {mac}"
                try:
                    await self.bot.send_message(chat_id=self.chat_id, text=msg, parse_mode='Markdown')
                except Exception as e:
                    logger.error(f"Failed to send telegram notification: {e}")
        
        self.known_macs = current_macs
        self.first_run = False

    async def check_internet(self):
        """Checks if internet is up and monitors quality."""
        status = self.router.get_status()
        signal = self.router.get_signal_details()
        
        if not status:
            self.fail_count += 1
            is_online = False
        else:
            service_status = int(status.get('ConnectionStatus', 0))
            is_online = (service_status == 901)
            
            if is_online:
                self.fail_count = 0
                # Проверка на просадку
                if signal:
                    try:
                        rsrp = int(str(signal.get('rsrp', '0')).replace('dBm', '').strip())
                        sinr = int(str(signal.get('sinr', '0')).replace('dB', '').strip())
                        if sinr < 3 or rsrp < -105:
                            await self.bot.send_message(
                                chat_id=self.chat_id, 
                                text=f"⚠️ Внимание: Просадка связи!\nСкорость может упасть (SINR: {sinr} dB, RSRP: {rsrp} dBm)"
                            )
                    except: pass
            else:
                self.fail_count += 1

        if is_online != self.last_status:
            self.last_status = is_online
            msg = "✅ Интернет восстановлен" if is_online else "❌ Интернет упал"
            logger.info(msg)
            try:
                await self.bot.send_message(chat_id=self.chat_id, text=msg)
            except: pass

        if self.fail_count >= 5: # Reboot after ~5 minutes of downtime
            logger.warning("Internet down for 5 checks. Rebooting router...")
            try:
                await self.bot.send_message(chat_id=self.chat_id, text="⚠️ Интернет отсутствует более 5 минут. Перезагружаю роутер...")
            except: pass
            self.router.reboot()
            self.fail_count = 0
            await asyncio.sleep(120) # Give time to reboot

        return is_online

    async def check_traffic(self):
        """Checks data usage and notifies if nearing limit."""
        if not self.traffic_limit_gb:
            return

        stats = self.router.get_traffic_stats()
        if not stats:
            return

        # CurrentMonthDownload + CurrentMonthUpload in bytes
        download = int(stats.get('CurrentMonthDownload', 0))
        upload = int(stats.get('CurrentMonthUpload', 0))
        total_gb = (download + upload) / (1024**3)

        if total_gb > self.traffic_limit_gb * 0.9 and not self.notified_traffic:
            msg = f"⚠️ Warning: High data usage! {total_gb:.2f} GB used of {self.traffic_limit_gb} GB."
            await self.bot.send_message(chat_id=self.chat_id, text=msg)
            self.notified_traffic = True
        elif total_gb < self.traffic_limit_gb * 0.1:
            self.notified_traffic = False # Reset for new month

    async def run(self, interval=60, reboot_time="04:00"):
        while True:
            try:
                # 1. Connection check
                is_online = await self.check_internet()
                if is_online:
                    await self.check_traffic()
                    await self.check_devices()
                else:
                    # Optional: Reboot if offline for too long (e.g. 5 consecutive fails)
                    pass

                # 2. Nightly reboot check
                now = datetime.now().strftime("%H:%M")
                if now == reboot_time:
                    logger.info("Executing scheduled nightly reboot")
                    await self.bot.send_message(chat_id=self.chat_id, text="🌙 Nightly scheduled reboot...")
                    self.router.reboot()
                    await asyncio.sleep(61) # Skip the rest of this minute

            except Exception as e:
                logger.error(f"Monitor loop error: {e}")
            await asyncio.sleep(interval)
