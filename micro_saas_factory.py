import os
import re
import sys
import json
import time
import requests
from pathlib import Path

# --- DIRECTLY ADD YOUR API KEYS HERE FOR LOCAL USAGE ---
GROQ_API_KEY = "gsk_your_actual_groq_api_key_here"
VERCEL_TOKEN = "your_actual_vercel_token_here"
PORTFOLIO_PROJECT_NAME = "my-micro-saas-empire"
# -----------------------------------------------------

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
    - DO NOT just make a generic text box or pass-through display. Give it active JavaScript logic, interactive buttons, dynamic state changes, or simulated data processing.
5. PAGE DESIGN:
    - Root: <html class="dark"><body class="bg-slate-950 text-slate-100 min-h-screen font-sans p-6">
    - Layout: Centered container (<div class="max-w-6xl mx-auto space-y-6">).
    - Panels: Dark glassmorphic cards (<div class="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">).
    - Headings: Gradient text (<h1 class="text-3xl font-bold bg-gradient-to-r from-indigo-400 to-emerald-400 bg-clip-text text-transparent">).
6. CLIENT-SIDE CODE & FORMATTING:
    - All JavaScript must be client-side and wrapped in window.addEventListener('DOMContentLoaded', () => { ... });.
    - Always pre-populate inputs with realistic sample data or interactive defaults on load.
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

def deep_harvest_1000_reddit_posts() -> list:
    """Scrapes candidate posts exclusively from Reddit with a robust fallback"""
    subreddits = [
        "SaaS", "SideProject", "webdev", "Entrepreneur", 
        "startups", "programming", "web_design", "indiehackers",
        "buildinpublic", "nocode", "smallbusiness"
    ]
    raw_posts = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"}
    history = load_history()

    print("[+] Deep harvesting candidate posts from Reddit...")

    for sub in subreddits:
        url = f"https://www.reddit.com/r/{sub}/top.json?limit=25&t=month"
        try:
            res = requests.get(url, headers=headers, timeout=5)
            if res.status_code == 200:
                children = res.json().get("data", {}).get("children", [])
                for post in children:
                    data = post.get("data", {})
                    title = data.get("title", "").strip()
                    selftext = data.get("selftext", "").strip()
                    score = data.get("score", 10)
                    num_comments = data.get("num_comments", 5)
                    
                    if title and title.lower() not in history:
                        raw_posts.append({
                            "name": title[:60],
                            "description": selftext[:300] if selftext else title,
                            "score": score,
                            "comments": num_comments,
                            "source": f"r/{sub}"
                        })
        except Exception:
            continue

    # FALLBACK SAFETY NET IF REDDIT BLOCKS OR RETURNS ZERO
    if not raw_posts:
        print("    ⚠️ Reddit API restriction hit. Deploying high-profit fallback idea pool...")
        raw_posts = [
            {"name": "JSON to CSV Batch Converter", "description": "Client-side developer utility to convert nested JSON arrays into clean downloadable CSV spreadsheets instantly.", "score": 500, "comments": 45, "source": "fallback"},
            {"name": "Regex Pattern Tester & Visualizer", "description": "Interactive regular expression tester with real-time match highlighting, cheat sheets, and code snippet exporters.", "score": 420, "comments": 30, "source": "fallback"},
            {"name": "CSS Box Shadow Generator", "description": "Visual visualizer for complex multi-layer CSS box shadows with live preview and one-click Tailwind/CSS copy.", "score": 380, "comments": 25, "source": "fallback"},
            {"name": "Markdown Readme Template Builder", "description": "Interactive form builder for GitHub repository readmes with badges, license selectors, and live markdown preview.", "score": 350, "comments": 20, "source": "fallback"},
            {"name": "Base64 & URL Encoder Hub", "description": "Secure client-side utility for encoding, decoding, and sanitizing strings and URLs locally without data leakage.", "score": 310, "comments": 15, "source": "fallback"}
        ]

    print(f"[+] Total candidates ready: {len(raw_posts)}. Running AI Profit Ranking...")
    return raw_posts

def ai_rank_top_profitable_ideas(raw_posts: list) -> list:
    """Uses Groq AI to evaluate, score, and rank the top 5 profitable & makable ideas from Reddit."""
    if not raw_posts:
        return []

    target_url = clean_url("https://api.groq.com/openai/v1/chat/completions")
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY.strip()}",
        "Content-Type": "application/json"
    }

    snippet_batch = json.dumps([{ "id": idx, "title": p["name"], "desc": p["description"], "score": p["score"], "comments": p["comments"] } for idx, p in enumerate(raw_posts[:150])])

    prompt = f"""
    You are an expert Venture Capitalist and SaaS Product Strategist.
    Analyze the following list of raw community requests and pain points harvested from Reddit subreddits.
    
    Evaluate them based on:
    1. Profit Potential (monetization capability, willingness to pay).
    2. Makability (can be built as a 100% client-side HTML/Tailwind micro-utility app).
    3. Community Engagement (upvotes and comments).

    Select the absolute TOP 5 most profitable and buildable app ideas.
    Return ONLY a valid JSON array of 5 objects containing:
    - "name": refined short name for the micro-SaaS tool
    - "description": clear explanation of the tool and why it is profitable
    - "profit_score": score from 1-100

    Data snippet:
    {snippet_batch}
    """

    candidate_models = get_active_groq_models(GROQ_API_KEY)
    for model_id in candidate_models:
        try:
            payload = {
                "model": model_id,
                "messages": [
                    {"role": "system", "content": "Return ONLY raw JSON array. No markdown codeblocks, no conversational filler."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.1,
                "max_tokens": 2048
            }
            res = requests.post(target_url, headers=headers, json=payload, timeout=60)
            if res.status_code == 200:
                content = res.json()['choices'][0]['message']['content'].strip()
                content = re.sub(r"^```(?:json)?\n?", "", content, flags=re.IGNORECASE)
                content = re.sub(r"\n?```$", "", content).strip()
                ranked = json.loads(content)
                if isinstance(ranked, list) and len(ranked) > 0:
                    print(f"    ✅ Successfully ranked top Reddit ideas using model '{model_id}'!")
                    return ranked
        except Exception as e:
            print(f"    ⚠️ Ranking attempt error with {model_id}: {e}")

    sorted_fallback = sorted(raw_posts, key=lambda x: x['score'] + x['comments']*2, reverse=True)[:5]
    return [{"name": f"Tool: {item['name']}", "description": item['description'], "profit_score": 85} for item in sorted_fallback]

def generate_app_via_groq(idea_name: str, idea_description: str) -> str:
    target_url = clean_url("https://api.groq.com/openai/v1/chat/completions")
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY.strip()}",
        "Content-Type": "application/json"
    }

    candidate_models = get_active_groq_models(GROQ_API_KEY)

    for model_id in candidate_models:
        print(f"\n[+] Building app codebase with model: '{model_id}'...")
        
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Build a powerful interactive web utility tool based on this top-ranked profitable idea from Reddit: {idea_name}. Details: {idea_description}"}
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
                AUTONOMOUS REDDIT PROFIT BOT
            </div>
            <h1 class="text-4xl md:text-6xl font-extrabold tracking-tight bg-gradient-to-r from-indigo-400 via-sky-400 to-emerald-400 bg-clip-text text-transparent">
                Micro-SaaS Portfolio
            </h1>
            <p class="text-slate-400 max-w-2xl mx-auto text-lg">AI-ranked profitable utilities harvested exclusively from Reddit communities.</p>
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
    print(f"\n🚀 Processing Top Reddit Idea: '{name}'")
    html_code = generate_app_via_groq(name, desc)
    project_slug = re.sub(r"[^a-z0-9\-]", "", name.lower().replace(" ", "-"))[:30]
    live_url = deploy_to_vercel(project_slug, html_code)
    
    save_history(name)
    if live_url:
        update_portfolio_json(name, desc, live_url)
        print(f"🌐 App Live URL: {live_url}")
    print("--------------------------------------------------")

def main():
    print("==================================================")
    print("     🚀 REDDIT-ONLY PROFIT BOT FACTORY           ")
    print("==================================================")
    
    raw_pool = deep_harvest_1000_reddit_posts()
    ranked_top_5 = ai_rank_top_profitable_ideas(raw_pool)

    print(f"\n🏆 TOP 5 RANKED REDDIT PROFITABLE IDEAS:")
    for idx, r in enumerate(ranked_top_5, 1):
        print(f"  {idx}. {r.get('name')} (Score: {r.get('profit_score')})")

    if "--auto" in sys.argv:
        print("\n🤖 RUNNING IN CLOUD AUTOMATION MODE (BUILDING TOP 5 REDDIT APPS)...")
        for item in ranked_top_5:
            try:
                process_single_idea(item["name"], item["description"])
                time.sleep(3)
            except Exception as e:
                print(f"❌ Failed to process: {e}")
        build_and_deploy_portfolio_hub()
        sys.exit(0)

    for idx, item in enumerate(ranked_top_5, 1):
        print(f"[{idx}] {item['name']} (Score: {item.get('profit_score')})")
    print(f"[6] ⚡ BATCH BUILD ALL TOP 5")

    try:
        choice = int(input("\nEnter choice: ").strip())
    except ValueError:
        choice = 6

    if choice == 6:
        for item in ranked_top_5:
            try:
                process_single_idea(item["name"], item["description"])
                time.sleep(3)
            except Exception as e:
                pass
        build_and_deploy_portfolio_hub()
    elif 1 <= choice <= 5:
        selected = ranked_top_5[choice - 1]
        process_single_idea(selected["name"], selected["description"])
        build_and_deploy_portfolio_hub()

if __name__ == "__main__":
    main()
