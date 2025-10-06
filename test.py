import requests
from requests.auth import HTTPDigestAuth
import json
from datetime import datetime, timedelta
from typing import Dict, List
import argparse

# Sozlamalar
IP_ADDRESS = "192.168.1.253"
USERNAME = "admin"
PASSWORD = "Baccardi2020"
PORT = 80
USE_HTTPS = False

class HikvisionISAPI:
    def __init__(self):
        self.base_url = f"{'https' if USE_HTTPS else 'http'}://{IP_ADDRESS}:{PORT}/ISAPI"
        self.auth = HTTPDigestAuth(USERNAME, PASSWORD)
        self.session = requests.Session()
        self.session.auth = self.auth
        self.session.verify = False

    def _request(self, method: str, endpoint: str, data: Dict = None) -> Dict:
        url = f"{self.base_url}/{endpoint}"
        try:
            headers = {'Content-Type': 'application/json'}
            response = self.session.post(url, json=data, headers=headers, timeout=10) if method == 'POST' else self.session.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            return {'error': str(e), 'status_code': response.status_code if 'response' in locals() else None, 'response_text': response.text if 'response' in locals() else ''}

    def search_users(self) -> Dict:
        endpoint = 'AccessControl/UserInfo/Search?format=json'
        search_data = {
            "UserInfoSearchCond": {
                "searchID": "1",
                "searchResultPosition": 0,
                "maxResults": 30
            }
        }
        return self._request('POST', endpoint, search_data)

    def search_cards(self) -> Dict:
        endpoint = 'AccessControl/CardInfo/Search?format=json'
        search_data = {
            "CardInfoSearchCond": {
                "searchID": "1",
                "searchResultPosition": 0,
                "maxResults": 30
            }
        }
        return self._request('POST', endpoint, search_data)

    def get_attendance_events(self, start_time: str, end_time: str, employee_no: str = None) -> Dict:
        endpoint = 'AccessControl/AcsEvent?format=json'
        search_data = {
            "AcsEventCond": {
                "searchID": "1",
                "searchResultPosition": 0,
                "maxResults": 100,
                "major": 5,  # Access control events
                "startTime": start_time,  # YYYY-MM-DDTHH:MM:SS
                "endTime": end_time
            }
        }
        if employee_no:
            search_data["AcsEventCond"]["employeeNoString"] = employee_no
        return self._request('POST', endpoint, search_data)

    def get_user_face_photo(self, employee_no: str) -> bytes:
        endpoint = f'AccessControl/FaceInfo/{employee_no}/picture?format=jpeg'
        try:
            response = self.session.get(f"{self.base_url}/{endpoint}", timeout=10)
            response.raise_for_status()
            return response.content
        except requests.exceptions.RequestException as e:
            return {'error': str(e)}

def calculate_working_hours(events: List[Dict]) -> Dict[str, float]:
    """Attendance eventsdan ish vaqtini hisoblash (soatda)"""
    user_hours = {}
    for event in events:
        employee_no = event.get('employeeNoString')
        if not employee_no:
            continue
        if employee_no not in user_hours:
            user_hours[employee_no] = {'entries': [], 'total_hours': 0.0}
        
        event_time = datetime.fromisoformat(event['time'].replace('Z', '+00:00'))
        minor = int(event.get('minor', 0))
        
        if minor == 75:  # Check-in
            user_hours[employee_no]['entries'].append(('in', event_time))
        elif minor == 76:  # Check-out
            user_hours[employee_no]['entries'].append(('out', event_time))
    
    for employee_no, data in user_hours.items():
        entries = sorted(data['entries'], key=lambda x: x[1])
        total = 0.0
        current_in = None
        for action, time in entries:
            if action == 'in':
                current_in = time
            elif action == 'out' and current_in:
                total += (time - current_in).total_seconds() / 3600
                current_in = None
        data['total_hours'] = round(total, 2)
    
    return user_hours

def save_to_json(data: Dict, filename: str = 'hikvision_data.json'):
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"Ma'lumotlar {filename} ga saqlandi.")

def main(args):
    api = HikvisionISAPI()
    results = {}
    
    if args.fetch == 'users' or args.fetch == 'all':
        users = api.search_users()
        results['users'] = users
        print("Foydalanuvchilar:", json.dumps(users, indent=2, ensure_ascii=False))
        
        # Rasmlarni saqlash
        if 'UserInfoList' in users and 'UserInfo' in users['UserInfoList']:
            user_list = users['UserInfoList']['UserInfo'] if isinstance(users['UserInfoList']['UserInfo'], list) else [users['UserInfoList']['UserInfo']]
            for user in user_list:
                employee_no = user.get('employeeNo')
                if employee_no:
                    photo = api.get_user_face_photo(employee_no)
                    if isinstance(photo, bytes):
                        filename = f"user_{employee_no}_face.jpg"
                        with open(filename, 'wb') as f:
                            f.write(photo)
                        print(f"Rasm saqlandi: {filename}")
                    else:
                        print(f"Rasm xatosi (employeeNo: {employee_no}):", photo)
    
    if args.fetch == 'cards' or args.fetch == 'all':
        cards = api.search_cards()
        results['cards'] = cards
        print("Kartalar:", json.dumps(cards, indent=2, ensure_ascii=False))
    
    if args.fetch == 'attendance' or args.fetch == 'all':
        # Vaqt oralig'i
        start_time = args.start or (datetime.now() - timedelta(days=7)).isoformat()
        end_time = args.end or datetime.now().isoformat()
        events = api.get_attendance_events(start_time, end_time)
        results['attendance_events'] = events
        print("Attendance events:", json.dumps(events, indent=2, ensure_ascii=False))
        
        # Ish vaqtini hisoblash
        if 'AcsEvent' in events and 'InfoList' in events['AcsEvent']:
            event_list = events['AcsEvent']['InfoList'] if isinstance(events['AcsEvent']['InfoList'], list) else [events['AcsEvent']['InfoList']]
            working_hours = calculate_working_hours(event_list)
            results['working_hours'] = working_hours
            print("Ish vaqtlari:", json.dumps(working_hours, indent=2, ensure_ascii=False))
    
    # JSON ga saqlash
    save_to_json(results)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hikvision ISAPI integratsiyasi")
    parser.add_argument('--fetch', choices=['users', 'cards', 'attendance', 'all'], required=True, help="Nima olish kerak")
    parser.add_argument('--start', help="Boshlanish vaqti (YYYY-MM-DDTHH:MM:SS)")
    parser.add_argument('--end', help="Tugash vaqti (YYYY-MM-DDTHH:MM:SS)")
    args = parser.parse_args()
    main(args)