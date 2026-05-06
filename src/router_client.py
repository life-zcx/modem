import logging
import os
from huawei_lte_api.Client import Client
from huawei_lte_api.Connection import Connection

logger = logging.getLogger(__name__)

class RouterClient:
    def __init__(self, ip, password, username='admin'):
        # Если это IPv6 адрес (есть двоеточия), его нужно обернуть в [ ] для URL
        formatted_ip = f"[{ip}]" if ':' in ip and not ip.startswith('[') else ip
        self.url = f'http://{username}:{password}@{formatted_ip}/'
        self.ip = ip
        self.password = password
        self.username = username
        self.connection = None
        self.client = None

    def connect(self):
        try:
            self.disconnect() # На всякий случай закроем старое
            self.connection = Connection(self.url)
            self.client = Client(self.connection)
            
            # Явный логин
            self.client.user.login(self.username, self.password)
            logger.info("Connected and logged in to router (Session Refreshed)")
        except Exception as e:
            logger.error(f"Failed to connect to router: {e}")
            self.client = None
            self.connection = None

    def disconnect(self):
        if self.connection:
            try:
                self.connection.close()
            except:
                pass
            self.connection = None
            self.client = None

    def ensure_connected(self):
        """Проверяет сессию и перезаходит при коде 100003"""
        try:
            if not self.client:
                self.connect()
                return

            # Проверяем статус. Если там ошибка 100003 — переподключаемся.
            curr_status = self.client.monitoring.status()
            if isinstance(curr_status, dict) and '100003' in str(curr_status):
                logger.info("Session invalid (100003 detected), reconnecting...")
                self.connect()
        except Exception:
            logger.info("Connection unstable, reconnecting...")
            self.connect()

    def get_status(self):
        try:
            self.ensure_connected()
            return self.client.monitoring.status()
        except:
            return None

    def set_guest_wifi(self, enabled=True):
        try:
            self.ensure_connected()
            state = '1' if enabled else '0'
            current_data = self.connection.get('wlan/multi-basic-settings')
            
            if not current_data or '100003' in str(current_data):
                self.connect()
                current_data = self.connection.get('wlan/multi-basic-settings')

            current_data['modify_guest_ssid'] = '1'
            current_data['WifiRestart'] = '1'
            if 'DbhoEnable' in current_data: del current_data['DbhoEnable']

            ssids = current_data.get('Ssids', {}).get('Ssid', [])
            if isinstance(ssids, dict): ssids = [ssids]
            
            found = False
            for s in ssids:
                if str(s.get('wifiisguestnetwork')) == '1' or str(s.get('Index')) == '2':
                    s['WifiEnable'] = state
                    found = True
            
            if not found: return False
            res = self.connection.post_set('wlan/multi-basic-settings', current_data)
            return res == 'OK' or res == '0'
        except Exception as e:
            logger.error(f"Error toggling guest wifi: {e}")
            return False

    def toggle_guest_wifi(self, enable: bool):
        return self.set_guest_wifi(enable)

    def get_guest_wifi_status(self):
        try:
            self.ensure_connected()
            settings = self.connection.get('wlan/multi-basic-settings')
            ssids = settings.get('Ssids', {}).get('Ssid', [])
            if not isinstance(ssids, list): ssids = [ssids]
            for s in ssids:
                if s.get('Index') == '2' or s.get('wifiisguestnetwork') == '1':
                    return s.get('WifiEnable') == '1'
            return False
        except:
            return False

    def get_connected_devices(self):
        try:
            self.ensure_connected()
            endpoints = ['lan/HostInfo', 'wlan/host-list']
            unique_hosts = {}
            for ep in endpoints:
                try:
                    res = self.connection.get(ep)
                    if not res or not isinstance(res, dict): continue
                    hosts = res.get('Hosts', {}).get('Host') or res.get('HostInfo')
                    if not hosts: continue
                    if not isinstance(hosts, list): hosts = [hosts]
                    for h in hosts:
                        mac = h.get('MacAddress') or h.get('ID')
                        if mac and str(h.get('Active', h.get('Status', '0'))) == '1':
                            unique_hosts[mac] = h
                except: continue
            return list(unique_hosts.values())
        except:
            return []

    def get_traffic_stats(self):
        try:
            self.ensure_connected()
            return self.client.monitoring.traffic_statistics()
        except:
            return {}

    def reboot(self):
        try:
            self.ensure_connected()
            return self.client.device.reboot()
        except:
            return None

    def get_signal_details(self, retry=True):
        try:
            self.ensure_connected()
            return self.client.device.signal()
        except Exception as e:
            if '100003' in str(e) and retry:
                logger.info("Token expired during signal check, forcing reconnect...")
                self.connect()
                return self.get_signal_details(retry=False)
            logger.error(f"Signal details error: {e}")
            return None