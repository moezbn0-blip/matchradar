import os
import requests
from fastapi import FastAPI, HTTPException, Query, Form
from fastapi.responses import HTMLResponse
from datetime import datetime

app = FastAPI(title="MatchRadar AI - Full App")

FOOTBALL_API_KEY = "8df931e291126418f48822de570c42ce" 
API_URL = "https://v3.football.api-sports.io"
HEADERS = {'x-apisports-key': FOOTBALL_API_KEY}

D17_OFFICIAL_NUMBER = "51705290"

# قاعدة بيانات المستخدمين وحالة اشتراكهم
USERS_DATABASE = {
    "moez_user": {"name": "Moez (VIP)", "status": "VIP"},
    "test_user": {"name": "Ahmed (Free)", "status": "Free"}
}

PENDING_PAYMENTS = {}

def get_team_conversion_stats(team_id: int, league_id: int, season: int):
    url = f"{API_URL}/teams/statistics"
    params = {"league": league_id, "season": season, "team": team_id}
    response = requests.get(url, headers=HEADERS, params=params)
    if response.status_code != 200: return {"scored": 1.5, "conceded": 1.2}
    data = response.json()
    try:
        goals_for = data['response']['goals']['for']['average']['total'] or 1.5
        goals_against = data['response']['goals']['against']['average']['total'] or 1.2
        return {"scored": float(goals_for), "conceded": float(goals_against)}
    except (KeyError, TypeError): return {"scored": 1.5, "conceded": 1.2}

@app.get("/todays-matches")
async def get_todays_matches():
    today = datetime.now().strftime('%Y-%m-%d')
    url = f"{API_URL}/fixtures"
    response = requests.get(url, headers=HEADERS, params={"date": today})
    if response.status_code != 200: raise HTTPException(status_code=500, detail="خطأ في جلب البيانات.")
    data = response.json()
    matches_list = []
    for item in data.get('response', [])[:20]: 
        matches_list.append({
            "fixture_id": item['fixture']['id'],
            "league": item['league']['name'],
            "match": f"{item['teams']['home']['name']} VS {item['teams']['away']['name']}"
        })
    return {"matches": matches_list}

@app.post("/submit-payment")
async def submit_payment(username: str = Form(...), tx_info: str = Form(...)):
    if username not in USERS_DATABASE:
        USERS_DATABASE[username] = {"name": username, "status": "Free"}
    PENDING_PAYMENTS[username] = {"tx_info": tx_info, "time": datetime.now().strftime('%H:%M')}
    return {"success": True}

@app.post("/admin/approve-vip")
async def approve_vip(username: str = Form(...), admin_password: str = Form(...)):
    if admin_password != "moez2026": raise HTTPException(status_code=401, detail="كلمة مرور خاطئة")
    if username in USERS_DATABASE:
        USERS_DATABASE[username]["status"] = "VIP"
        if username in PENDING_PAYMENTS: del PENDING_PAYMENTS[username]
        return {"success": True}
    raise HTTPException(status_code=404, detail="المستخدم غير موجود")

@app.get("/analyze-vip/{fixture_id}")
async def analyze_vip_match(fixture_id: int, username: str = Query(...)):
    user = USERS_DATABASE.get(username)
    if not user or user["status"] != "VIP":
        raise HTTPException(status_code=403, detail="طلب ترقية VIP")

    response = requests.get(f"{API_URL}/fixtures", headers=HEADERS, params={"id": fixture_id})
    match_data = response.json()['response'][0]
    home_team = match_data['teams']['home']['name']
    away_team = match_data['teams']['away']['name']
    
    home_stats = get_team_conversion_stats(match_data['teams']['home']['id'], match_data['league']['id'], match_data['league']['season'])
    away_stats = get_team_conversion_stats(match_data['teams']['away']['id'], match_data['league']['id'], match_data['league']['season'])

    expected_home_goals = (home_stats['scored'] + away_stats['conceded']) / 2
    expected_away_goals = (away_stats['scored'] + home_stats['conceded']) / 2
    total_expected_goals = expected_home_goals + expected_away_goals

    gg_probability = min(95.0, max(5.0, (expected_home_goals * expected_away_goals) * 35))
    over_25_probability = min(95.0, 75.0 + (total_expected_goals * 5)) if total_expected_goals >= 3.0 else (50.0 + (total_expected_goals * 10) if total_expected_goals >= 2.0 else max(5.0, total_expected_goals * 25))

    return {
        "match": f"{home_team} vs {away_team}",
        "gg": f"{round(gg_probability, 1)}%",
        "over25": f"{round(over_25_probability, 1)}%",
        "tip": "🔥 توصية VIP ذهبية ومؤكدة" if gg_probability > 65 else "أفضلية تكتيكية حذرة"
    }

# الواجهة البصرية للتطبيق (Frontend)
@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    return """
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>MatchRadar AI - VIP</title>
        <script src="https://cdn.tailwindcss.com"></script>
        <link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;700&display=swap" rel="stylesheet">
        <style>body { font-family: 'Cairo', sans-serif; background-color: #0f172a; }</style>
    </head>
    <body class="text-slate-100 min-h-screen flex flex-col justify-between max-w-md mx-auto shadow-2xl bg-slate-900">
        
        <header class="bg-emerald-600 p-4 text-center rounded-b-2xl shadow-lg flex justify-between items-center">
            <h1 class="text-xl font-bold tracking-wide">📡 MatchRadar VIP</h1>
            <select id="userSelect" class="bg-emerald-800 text-xs p-1 rounded border-none text-white">
                <option value="moez_user">Moez (VIP Account)</option>
                <option value="test_user">Ahmed (Free Account)</option>
            </select>
        </header>

        <main class="p-4 flex-grow overflow-y-auto mb-16">
            <div id="matchesView" class="space-y-3">
                <h2 class="text-sm text-slate-400 font-bold mb-2">⚽ مباريات اليوم الحية والتحليلات:</h2>
                <div id="matchesList" class="space-y-2 text-center text-slate-400 pt-4">جاري جلب المباريات الحية...</div>
            </div>

            <div id="analysisView" class="hidden space-y-4 bg-slate-800 p-4 rounded-xl border border-slate-700">
                <button onclick="showView('matchesView')" class="text-xs text-emerald-400">← العودة للمباريات</button>
                <h3 id="anaMatchName" class="text-lg font-bold text-center text-emerald-400"></h3>
                <div class="grid grid-cols-2 gap-3 text-center">
                    <div class="bg-slate-900 p-3 rounded-lg"><div class="text-xs text-slate-400">احتمالية GG</div><div id="anaGG" class="text-2xl font-bold text-emerald-500">--</div></div>
                    <div class="bg-slate-900 p-3 rounded-lg"><div class="text-xs text-slate-400">احتمالية Over 2.5</div><div id="anaOver" class="text-2xl font-bold text-yellow-500">--</div></div>
                </div>
                <div class="bg-emerald-950 text-emerald-300 p-3 rounded-lg text-center font-bold text-sm" id="anaTip"></div>
            </div>

            <div id="paymentView" class="hidden space-y-4 text-center">
                <div class="bg-amber-950/50 border border-amber-500/30 p-4 rounded-xl text-amber-300 text-sm">
                    ⚠️ هذا التحليل مخصص لأعضاء <b>VIP</b> فقط! للاشتراك، قم بتحويل معلوم الاشتراك عبر تطبيق <b>D17</b> إلى الرقم التالي:
                </div>
                <div class="bg-slate-800 p-4 rounded-xl border-2 border-dashed border-emerald-500">
                    <span class="text-xs text-slate-400 block">رقم حساب D17 الرسمي:</span>
                    <span class="text-2xl font-bold text-white tracking-widest selection:bg-emerald-500 select-all">51705290</span>
                </div>
                <form id="payForm" onsubmit="submitPay(event)" class="space-y-3 text-right">
                    <div>
                        <label class="text-xs text-slate-400 block mb-1">اسم حسابك في التطبيق:</label>
                        <input type="text" id="payUser" required class="w-full bg-slate-800 border border-slate-700 p-2 rounded text-white text-sm">
                    </div>
                    <div>
                        <label class="text-xs text-slate-400 block mb-1">رقم عملية التحويل (أو تفاصيل الوصل):</label>
                        <input type="text" id="payTx" required placeholder="مثال: Tx 854125" class="w-full bg-slate-800 border border-slate-700 p-2 rounded text-white text-sm">
                    </div>
                    <button type="submit" class="w-full bg-emerald-600 p-2 rounded font-bold text-sm hover:bg-emerald-500">تأكيد إرسال الأموال</button>
                </form>
            </div>

            <div id="adminView" class="hidden space-y-4">
                <h3 class="text-lg font-bold text-amber-500">🔑 لوحة تحكم الآدمن (مُعز)</h3>
                <div class="space-y-2">
                    <input type="password" id="adminPass" placeholder="كلمة مرور الآدمن السرية" value="moez2026" class="w-full bg-slate-800 border border-slate-700 p-2 rounded text-white text-sm">
                    <button onclick="approveVIPUser()" class="w-full bg-amber-600 p-2 rounded text-sm font-bold">تفعيل حساب المستخدم المختار</button>
                </div>
                <div class="bg-slate-800 p-3 rounded text-xs space-y-1">
                    <p class="text-slate-400">💡 بمجرد وصول المال لهاتفك على الرقم 51705290، اختر الحساب التابع للزبون من القائمة العلوية واضغط "تفعيل" ليفتح له قسم الـ VIP فوراً.</p>
                </div>
            </div>
        </main>

        <nav class="bg-slate-950 border-t border-slate-800 p-2 flex justify-around items-center rounded-t-2xl">
            <button onclick="showView('matchesView')" class="text-center text-xs text-slate-400 hover:text-emerald-400 focus:text-emerald-400"><span class="block text-lg">⚽</span>المباريات</button>
            <button onclick="showView('paymentView')" class="text-center text-xs text-slate-400 hover:text-emerald-400 focus:text-emerald-400"><span class="block text-lg">💳</span>ترقية D17</button>
            <button onclick="showView('adminView')" class="text-center text-xs text-slate-400 hover:text-amber-500 focus:text-amber-500"><span class="block text-lg">🔑</span>الآدمن</button>
        </nav>

        <script>
            function showView(viewId) {
                ['matchesView', 'analysisView', 'paymentView', 'adminView'].forEach(id => {
                    document.getElementById(id).classList.add('hidden');
                });
                document.getElementById(viewId).classList.remove('hidden');
                if(viewId === 'matchesView') loadMatches();
            }

            async class="math" def loadMatches() {
                try {
                    let r = await fetch('/todays-matches');
                    let d = await r.json();
                    let html = '';
                    d.matches.forEach(m => {
                        html += `
                        <div class="bg-slate-800 p-3 rounded-xl border border-slate-700 flex justify-between items-center text-right">
                            <div class="flex-grow">
                                <span class="text-[10px] text-emerald-400 block">${m.league}</span>
                                <span class="text-sm font-bold">${m.match}</span>
                            </div>
                            <button onclick="analyzeMatch(${m.fixture_id})" class="bg-emerald-600 hover:bg-emerald-500 text-white text-xs px-3 py-2 rounded-lg font-bold mr-2 shrink-0">تحليل VIP</button>
                        </div>`;
                    });
                    document.getElementById('matchesList').innerHTML = html || 'لا توجد مباريات حية مجدولة لليوم.';
                } catch(e) {
                    document.getElementById('matchesList').innerHTML = 'خطأ في جلب المباريات الحية.';
                }
            }

            async class="math" def analyzeMatch(id) {
                let user = document.getElementById('userSelect').value;
                let r = await fetch(/analyze-vip/${id}?username=${user});
                if (r.status === 403) {
                    document.getElementById('payUser').value = user;
                    showView('paymentView');
                    alert('عذراً! هذا الحساب مجاني، تم تحويلك لصفحة الدفع عبر D17 لتفعيل الـ VIP.');
                } else if (r.status === 200) {
                    let d = await r.json();
                    document.getElementById('anaMatchName').innerText = d.live_match;
                    document.getElementById('anaGG').innerText = d.vip_analytics.both_teams_to_score_GG;
                    document.getElementById('anaOver').innerText = d.vip_analytics.over_2_5_goals;
                    document.getElementById('anaTip').innerText = d.vip_expert_tip;
                    showView('analysisView');
                } else {
                    alert('حدث خطأ أثناء جلب التحليل الإحصائي.');
                }
            }

            async class="math" def submitPay(e) {
                e.preventDefault();
                let f = new FormData();
                f.append('username', document.getElementById('payUser').value);
                f.append('tx_info', document.getElementById('payTx').value);
                await fetch('/submit-payment', {method: 'POST', body: f});
                alert('تم إرسال الإشعار للآدمن بنجاح! سيتم تفعيل حسابك فور التحقق من تحويل الـ D17.');
                showView('matchesView');
            }

            async class="math" def approveVIPUser() {
                let user = document.getElementById('userSelect').value;
                let pass = document.getElementById('adminPass').value;
                let f = new FormData();
                f.append('username', user);
                f.append('admin_password', pass);
                let r = await fetch('/admin/approve-vip', {method: 'POST', body: f});
                if (r.ok) {
                    alert(برافو مُعز! تم تفعيل حساب ${user} ليصبح VIP بنجاح.);
                    showView('matchesView');
                } else {
                    alert('كلمة مرور الآدمن خاطئة أو حدث خطأ!');
                }
            }

            window.onload = loadMatches;
        </script>
    </body>
    </html>
    """
