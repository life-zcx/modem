import asyncio
import logging
import os
from dotenv import load_dotenv
from src.router_client import RouterClient
from src.telegram_bot import RouterBot
from src.monitor import RouterMonitor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def main():
    load_dotenv()
    
    # Load config
    router_ip = os.getenv('ROUTER_IP', '192.168.8.1')
    router_pass = os.getenv('ROUTER_PASSWORD')
    bot_token = os.getenv('TELEGRAM_BOT_TOKEN')
    chat_id = os.getenv('TELEGRAM_CHAT_ID')
    interval = int(os.getenv('CHECK_INTERVAL', 60))
    limit_gb = float(os.getenv('TRAFFIC_LIMIT_GB', 100))

    if not router_pass or not bot_token or not chat_id:
        logger.error("Missing configuration in .env file!")
        return

    # Initialize components
    router = RouterClient(router_ip, router_pass)
    
    try:
        router.connect()
    except Exception as e:
        logger.error(f"Could not connect to router at startup: {e}")

    bot = RouterBot(bot_token, router, chat_id)
    monitor = RouterMonitor(router, bot.app.bot, chat_id, limit_gb)

    # Start bot and monitor
    await bot.setup()
    monitor_task = asyncio.create_task(monitor.run(interval))

    logger.info("System is running. Press Ctrl+C to stop.")
    
    # Run until cancelled
    try:
        await asyncio.Future() # Wait forever
    except asyncio.CancelledError:
        pass

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("System stopped by user")
