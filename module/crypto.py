import requests

class CryptoPay:
    def __init__(self, crypto_key):
        self.base_url = "https://pay.crypt.bot/api"
        self.headers = {
            "Crypto-Pay-API-Token": crypto_key,
            "Content-Type": "application/json"
        }

    def get_pay_link(self, amount):
        data = {"asset": "USDT", "amount": amount}
        response = requests.post(f'{self.base_url}/createInvoice', headers=self.headers, json=data)
        if response.ok:
            response_data = response.json()
            return response_data['result']['pay_url'], response_data['result']['invoice_id']
        return None, None

    def check_payment_status(self, invoice_id):
        response = requests.post(f'{self.base_url}/getInvoices', headers=self.headers, json={})
        
        if response.ok:
            invoices = response.json()
            for invoice in invoices.get('result', []):
                if invoice['invoice_id'] == invoice_id:
                    return invoice['status']
            return "Invoice not found"
        else:
            print(f"Ошибка при запросе к API: {response.status_code}, {response.text}")
            return None

    def get_usd_to_rub_rate(self):
        response = requests.get(f'{self.base_url}/getExchangeRates', headers=self.headers)

        if response.ok:
            rates = response.json()
            for rate in rates.get('result', []):
                # Проверяем, существуют ли нужные ключи
                if 'asset' in rate and 'rate' in rate:
                    if rate['asset'] == 'USD':
                        return rate['rate']
            return None  # USD rate not found
        else:
            print(f"Ошибка при запросе к API: {response.status_code}, {response.text}")
            return None
