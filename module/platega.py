import requests
import json
import time

class PlategaIO:
    def __init__(self, merchant_id, secret_key):
        self.base_url = "https://app.platega.io"
        self.headers = {
            'Content-Type': 'application/json',
            'X-MerchantId': merchant_id,
            'X-Secret': secret_key
        }
    
    def create(self, amount, description, currency="RUB", payment_method=2, payload=""):
        url = f"{self.base_url}/transaction/process"
        
        data = {
            "paymentMethod": payment_method,
            "paymentDetails": {
                "amount": amount,
                "currency": currency
            },
            "description": description,
            "return": "https://t.me/",
            "failedUrl": "https://t.me/",
            "payload": payload
        }
        
        response = requests.post(url, headers=self.headers, data=json.dumps(data))
        return response.json()
    
    def check(self, transaction_id):
        url = f"{self.base_url}/transaction/{transaction_id}"
        
        response = requests.get(url, headers=self.headers)
        return response.json()['status']
