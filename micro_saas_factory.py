import os
import re
import sys
import json
import time
import requests
from pathlib import Path

# Pull API Credentials securely from Environment Variables (GitHub Secrets)
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
VERCEL_TOKEN = os.environ.get("VERCEL_TOKEN")
PORTFOLIO_PROJECT_NAME = "my-micro-saas-empire"

HISTORY_FILE = Path("generated_history.json")
PORTFOLIO_FILE = Path("portfolio.json")

SYSTEM_PROMPT = """
You are an expert Frontend Engineer and Product Maker building high-utility micro-SaaS web applications.
Generate a complete, fully functional, responsive dark-mode single-page application.

STRICT CODE CONSTRAINTS:
1. OUTPUT ONLY RAW HTML starting with <!DOCTYPE html> and ending with </html>.
2. DO NOT write custom CSS token classes or long <style> tags. Use ONLY standard Tailwind CSS classes inline via CDN: <script src="https://cdn.tailwindcss.com"></script>.
3. ANALYTICS:
    - Always include <script defer src="/_vercel/insights/script.js"></script> inside the <head> tag of the document.
4. APP CONCEPT & FUNCTIONALITY:
    - Transform the given topic or discussion title into a **real, interactive micro-utility** (e.g., an interactive calculator, checker, analyzer, visualizer, generator, converter, or structured assessment dashboard). 
    - DO NOT just make a generic text box or pass-through display unless the app is specifically a text editor. Give it active JavaScript logic, interactive buttons, dynamic state changes, charts, or simulated data processing.
5. PAGE DESIGN:
    - Root: <html class="dark"><body class="bg-slate-950 text-slate-100 min-h-screen font-sans p-6">
    - Layout: Centered container (<div class="max-w-6xl mx-auto space-y-6">).
    - Panels: Dark glassmorphic cards (<div class="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">).
    - Headings: Gradient text (<h1 class="text-3xl font-bold bg-gradient-to-r from-indigo-400 to-emerald-400 bg-clip-text text-transparent">).
6. CLIENT-SIDE CODE & FORMATTING:
    - All JavaScript must be client-side and wrapped in window.addEventListener('DOMContentLoaded', () => { ... });.
    - Always pre-populate inputs with realistic sample data or interactive defaults on load so the app looks alive immediately.
    - When generating code or output text in JS, join with single newlines `.join('\\n')` or template literals so actual line breaks render instead of literal '\\n' characters.
"""

def clean_url(raw_url: str) -> str:
    match = re.search(r'https://[^\s"\'\]\)]+', raw_url)
    return match.group(0) if match else raw_url.strip()

def load_history() -> set:
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return set(data) if isinstance(data, list) else set()
        except Exception:
            pass
    return set()

def save_history(idea_name: str):
    history = load_history()
    history.add(idea_name.strip().lower())
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(list(history), f, indent=2)

def update_portfolio_json(name: str, desc: str, url: str):
    portfolio = []
    if PORTFOLIO_FILE.exists():
        try:
            with open(PORTFOLIO_FILE, "r", encoding="utf-8") as f:
                portfolio = json.load(f)
        except Exception:
            pass
    
    if not any(item["url"] == url for item in portfolio):
        portfolio.append({
            "name": name,
            "description": desc,
            "url": url,
            "date": time.strftime("%Y-%m-%d")
        })
        with open(PORTFOLIO_FILE, "w", encoding="utf-8") as f:
            json.dump(portfolio, f, indent=2)

def sanitize_html_output(raw_text: str) -> str:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:html)?\n?", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\n?```$", "", cleaned).strip()

    match = re.search(r'(<!DOCTYPE html.*?>.*?</html>)', cleaned, re.DOTALL | re.IGNORECASE)
    if match and len(match.group(1).strip()) > 300:
        return match.group(1).strip()

    match_html = re.search(r'(<html.*?>.*?</html>)', cleaned, re.DOTALL | re.IGNORECASE)
    if match_html and len(match_html.group(1).strip()) > 300:
        return f"<!DOCTYPE html>\n{match_html.group(1).strip()}"

    return ""

def get_active_groq_models(api_key: str) -> list:
    url = clean_url("https://api.groq.com/openai/v1/models")
    headers = {"Authorization": f"Bearer {api_key.strip()}"}
    try:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            data = response.json().get("data", [])
            active_ids = [m["id"] for m in data if "id" in m]
            preferred = ["llama-3.3-70b-versatile", "llama3-70b-8192", "qwen-2.5-32b"]
            available = [m for m in preferred if m in active_ids]
            if available:
                return available
            valid_text = [m for m in active_ids if not any(x in m.lower() for x in ["whisper", "guard", "vision", "tool"])]
            if valid_text:
                return valid_text
    except Exception:
        pass
    return ["llama-3.3-70b-versatile", "qwen-2.5-32b"]

def scrape_hacker_news() -> list:
    ideas = []
    history = load_history()
    print("[+] Scanning Hacker News for software & developer requests...")
    try:
        top_stories_url = "https://hacker-news.firebaseio.com/v0/askstories.json"
        res = requests.get(top_stories_url, timeout=5)
        if res.status_code == 200:
            story_ids = res.json()[:30]
            for s_id in story_ids:
                item_url = f"https://hacker-news.firebaseio.com/v0/item/{s_id}.json"
                item_res = requests.get(item_url, timeout=3)
                if item_res.status_code == 200:
                    data = item_res.json()
                    title = data.get("title", "").strip()
                    text = data.get("text", "").strip()
                    if title and title.lower() not in history:
                        if not any(i['name'] == title[:60] for i in ideas):
                            ideas.append({
                                "name": title[:60],
                                "description": text[:250] if text else title
                            })
    except Exception as e:
        print(f"    ⚠️ Hacker News notice: {e}")
    return ideas

def scrape_reddit_pain_points() -> list:
    subreddits = [
        "SaaS", "SideProject", "webdev", "Entrepreneur", 
        "startups", "programming", "web_design", "indiehackers",
        "buildinpublic", "nocode", "smallbusiness", "Python", "javascript"
    ]
    ideas = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MicroSaaSFactory/2.2"}
    history = load_history()

    print("[+] Scanning subreddits with expanded trigger filters...")
    
    for sub in subreddits:
        for time_filter in ["day", "week"]:
            url = f"https://www.reddit.com/r/{sub}/top.json?limit=40&t={time_filter}"
            try:
                res = requests.get(url, headers=headers, timeout=5)
                if res.status_code == 200:
                    posts = res.json().get("data", {}).get("children", [])
                    for post in posts:
                        data = post.get("data", {})
                        title = data.get("title", "").strip()
                        selftext = data.get("selftext", "").strip()
                        combined = f"{title} {selftext}".lower()

                        if title.lower() in history:
                            continue

                        trigger_words = [
                            "is there a tool", "looking for an app", "simple utility", 
                            "generator", "converter", "how do i convert", "free tool",
                            "wish there was a", "anyone know a tool", "need a script",
                            "looking for a simple", "help me automate", "build a",
                            "mini app", "browser extension", "formatter", "calculator",
                            "parser", "tracker", "dashboard", "extractor", "editor",
                            "fast way to", "solution for", "plugin", "utility"
                        ]

                        if any(k in combined for k in trigger_words):
                            if not any(i['name'] == title[:60] for i in ideas):
                                ideas.append({
                                    "name": title[:60],
                                    "description": selftext[:250] if selftext else title
                                })
            except Exception:
                continue

    hn_ideas = scrape_hacker_news()
    for hni in hn_ideas:
        if hni["name"].lower() not in history:
            ideas.append(hni)

    ideas = sorted(ideas, key=lambda x: len(x['description']), reverse=True)

    fallback_pool = [
        {"name": "JWT Decoder & Debugger", "description": "Client-side JSON Web Token decoder to view payload data and verify signatures locally without sending data to a server."},
        {"name": "Markdown Table Generator", "description": "Visual spreadsheet-like grid that auto-generates formatted Markdown tables for GitHub readmes."},
        {"name": "Color Palette Extractor", "description": "Upload an image and extract the dominant hex color palette automatically using client-side canvas processing."},
        {"name": "Bcrypt Hash Generator", "description": "Client-side bcrypt hash generator and verifier for quick password hash testing."},
        {"name": "Base64 Image Encoder", "description": "Drag and drop images to get the Base64 data URI, or paste a string to see the image preview."}
    ]

    for fb in fallback_pool:
        if fb["name"].lower() not in history and len(ideas) < 20:
            ideas.append(fb)

    return ideas[:20]

def generate_app_via_groq(idea_name: str, idea_description: str) -> str:
    target_url = clean_url("https://api.groq.com/openai/v1/chat/completions")
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY.strip()}",
        "Content-Type": "application/json"
    }

    candidate_models = get_active_groq_models(GROQ_API_KEY)

    for model_id in candidate_models:
        print(f"\n[+] Generating codebase with model: '{model_id}'...")
        
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Build a powerful interactive web utility tool based on this topic: {idea_name}. Context/Details: {idea_description}"}
        ]

        for attempt in range(1, 4):
            payload = {
                "model": model_id,
                "messages": messages,
                "temperature": 0.2,
                "max_tokens": 4096
            }

            try:
                response = requests.post(target_url, headers=headers, json=payload, timeout=60)
                if response.status_code == 200:
                    data = response.json()
                    raw_html = data['choices'][0]['message']['content']
                    sanitized = sanitize_html_output(raw_html)
                    
                    if sanitized and "</html>" in sanitized.lower():
                        print(f"    ✅ Complete HTML document generated successfully ({len(sanitized)} bytes)!")
                        return sanitized
                    else:
                        print(f"    ⚠️ Attempt {attempt}: Output malformed or missing </html>. Requesting self-correction...")
                        messages.append({"role": "assistant", "content": raw_html})
                        messages.append({"role": "user", "content": "ERROR: Your previous response did not return a complete, valid raw HTML document starting with <!DOCTYPE html> and ending with </html>. Fix the formatting immediately. OUTPUT ONLY RAW HTML."})
                elif response.status_code == 429:
                    print(f"    ⏳ Rate limit hit (429). Retrying in 10 seconds...")
                    time.sleep(10)
                else:
                    print(f"    ⚠️ API error status {response.status_code}. Trying next attempt...")
            except Exception as e:
                print(f"    ⚠️ Request exception: {e}. Retrying...")
                time.sleep(2)

    raise Exception("Failed to generate complete HTML codebase after smart error recovery attempts.")

def deploy_to_vercel(project_slug: str, html_code: str) -> str:
    token = VERCEL_TOKEN.strip()
    target_url = clean_url("https://api.vercel.com/v13/deployments")
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    try:
        requests.post(clean_url("https://api.vercel.com/v9/projects"), headers=headers, json={"name": project_slug})
    except:
        pass

    payload = {
        "name": project_slug,
        "files": [{"file": "index.html", "data": html_code}],
        "routes": [{"src": "/(.*)", "dest": "/index.html"}],
        "projectSettings": {"framework": None},
        "target": "production"
    }
    
    response = requests.post(target_url, headers=headers, json=payload)
    if response.status_code in [200, 201]:
        data = response.json()
        deploy_url = data.get("url")
        return f"https://{project_slug}.vercel.app"
    return ""

def build_and_deploy_portfolio_hub():
    if not PORTFOLIO_FILE.exists():
        return
    
    print("\n[+] Rebuilding Master Portfolio Hub...")
    try:
        with open(PORTFOLIO_FILE, "r", encoding="utf-8") as f:
            apps = json.load(f)
    except:
        return

    cards_html = ""
    for app in reversed(apps):
        cards_html += f"""
        <a href="{app['url']}" target="_blank" class="group block p-6 bg-slate-900 border border-slate-800 rounded-2xl shadow-lg hover:border-indigo-500 hover:shadow-indigo-500/20 transition-all duration-300 transform hover:-translate-y-1">
            <h3 class="text-xl font-bold text-slate-100 group-hover:text-indigo-400 mb-2">{app['name']}</h3>
            <p class="text-sm text-slate-400 line-clamp-2">{app['description']}</p>
            <div class="mt-4 flex items-center justify-between text-xs font-mono text-slate-500">
                <span>{app['date']}</span>
                <span class="text-indigo-500 group-hover:text-indigo-400 font-semibold flex items-center gap-1">Launch App &rarr;</span>
            </div>
        </a>
        """

    hub_html = f"""<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>My Micro-SaaS Empire</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <!-- Vercel Web Analytics Script -->
    <script defer src="/_vercel/insights/script.js"></script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen font-sans antialiased selection:bg-indigo-500/30">
    <div class="max-w-6xl mx-auto px-6 py-16 space-y-12">
        <header class="text-center space-y-4">
            <div class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-500/10 border border-indigo-500/20 text-indigo-400 text-xs font-mono tracking-wide mb-4">
                <span class="relative flex h-2 w-2"><span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span><span class="relative inline-flex rounded-full h-2 w-2 bg-indigo-500"></span></span>
                AUTONOMOUS CLOUD FACTORY
            </div>
            <h1 class="text-4xl md:text-6xl font-extrabold tracking-tight bg-gradient-to-r from-indigo-400 via-sky-400 to-emerald-400 bg-clip-text text-transparent">
                Micro-SaaS Portfolio
            </h1>
            <p class="text-slate-400 max-w-2xl mx-auto text-lg">A growing collection of free, client-side browser utilities built and deployed autonomously.</p>
        </header>
        <main class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {cards_html}
        </main>
    </div>
</body>
</html>"""

    hub_url = deploy_to_vercel(PORTFOLIO_PROJECT_NAME, hub_html)
    if hub_url:
        print(f"    ✅ Storefront Updated: {hub_url}")

def process_single_idea(name: str, desc: str):
    print(f"\n🚀 Processing: '{name}'")
    
    html_code = generate_app_via_groq(name, desc)
    project_slug = re.sub(r"[^a-z0-9\-]", "", name.lower().replace(" ", "-"))[:30]
    live_url = deploy_to_vercel(project_slug, html_code)
    
    save_history(name)

    if live_url:
        update_portfolio_json(name, desc, live_url)

    print("--------------------------------------------------")
    if live_url:
        print(f"🌐 App Live URL: {live_url}")
    print("--------------------------------------------------")

def main():
    if not GROQ_API_KEY or not VERCEL_TOKEN:
        print("❌ CRITICAL ERROR: Missing GROQ_API_KEY or VERCEL_TOKEN in environment variables.")
        sys.exit(1)

    print("==================================================")
    print("     🚀 AUTONOMOUS MICRO-SAAS CLOUD FACTORY      ")
    print("==================================================")
    
    ideas = scrape_reddit_pain_points()

    if "--auto" in sys.argv:
        print("\n🤖 RUNNING IN CLOUD AUTOMATION MODE (BUILDING TOP 5 INTERACTIVE APPS)...")
        if ideas:
            target_batch = ideas[:5]
            for item in target_batch:
                try:
                    process_single_idea(item["name"], item["description"])
                    time.sleep(3)
                except Exception as e:
                    print(f"❌ Failed to process '{item['name']}': {e}")
            build_and_deploy_portfolio_hub()
        else:
            print("ℹ️ No unique ideas found. Exiting.")
        sys.exit(0)

    for idx, item in enumerate(ideas, 1):
        print(f"[{idx}] {item['name']}")
    print(f"[{len(ideas) + 1}] 💡 Custom Concept")
    print(f"[{len(ideas) + 2}] ⚡ BATCH BUILD ALL ({len(ideas)} apps)")

    try:
        choice = int(input("\nEnter choice: ").strip())
    except ValueError:
        choice = 1

    batch_option = len(ideas) + 2

    if choice == batch_option:
        for item in ideas:
            try:
                process_single_idea(item["name"], item["description"])
                time.sleep(3)
            except Exception as e:
                pass
        build_and_deploy_portfolio_hub()
    elif 1 <= choice <= len(ideas):
        selected = ideas[choice - 1]
        process_single_idea(selected["name"], selected["description"])
        build_and_deploy_portfolio_hub()
    else:
        name = input("App Name: ").strip() or "Custom Utility"
        desc = input("Description: ").strip() or "A client-side utility."
        process_single_idea(name, desc)
        build_and_deploy_portfolio_hub()

if __name__ == "__main__":
    main()
