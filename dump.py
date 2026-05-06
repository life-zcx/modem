import json
from huawei_lte_api.Connection import Connection

IP = "192.168.8.1" # Ваш IP
PASSWORD = "123_kulan"

url = f'http://admin:{PASSWORD}@{IP}/'

try:
    with Connection(url) as connection:
        data = connection.get('wlan/multi-basic-settings')
        print(json.dumps(data, indent=2, ensure_ascii=False))
except Exception as e:
    print(f"Ошибка: {e}")