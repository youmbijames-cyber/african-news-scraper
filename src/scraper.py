"""african-news-scraper — async scraper for African football news
Author: James Arthur Nadjo Youmbi (youmbijames-cyber)
"""
import asyncio, json, csv, sqlite3, re
from datetime import datetime
from pathlib import Path
import aiohttp
from bs4 import BeautifulSoup
import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

console = Console()
SOURCES = {
    "bbc-sport-africa": "https://www.bbc.com/sport/africa",
    "caf-online": "https://www.cafonline.com/news",
    "foot-afrique": "https://www.footafrique.com",
}

async def fetch(session, url):
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
            return await r.text() if r.status == 200 else None
    except Exception as e:
        console.print(f"[yellow]Warning:[/yellow] {url}: {e}")
        return None

def parse(html, source, keywords):
    soup = BeautifulSoup(html, "lxml")
    articles = []
    for tag in soup.find_all(["article","div"], class_=re.compile(r"article|post|news|story", re.I)):
        t = tag.find(["h1","h2","h3","a"])
        if not t: continue
        title = t.get_text(strip=True)
        if not title or len(title) < 10: continue
        if keywords and not any(k.lower() in title.lower() for k in keywords): continue
        link = t.get("href") or ""
        summary_tag = tag.find("p")
        articles.append({
            "title": title, "url": link, "source": source,
            "published_at": datetime.utcnow().isoformat()+"Z",
            "summary": summary_tag.get_text(strip=True)[:300] if summary_tag else "",
            "tags": [k for k in keywords if k.lower() in title.lower()],
            "scraped_at": datetime.utcnow().isoformat()+"Z",
        })
    return articles[:20]

async def scrape_all(keywords):
    all_articles = []
    async with aiohttp.ClientSession(headers={"User-Agent": "StarNewsScraper/1.0"}) as session:
        pages = await asyncio.gather(*[fetch(session, url) for url in SOURCES.values()])
    for (source, _), html in zip(SOURCES.items(), pages):
        if html:
            arts = parse(html, source, keywords)
            all_articles.extend(arts)
            console.print(f"[green]+{len(arts)}[/green] articles from [bold]{source}[/bold]")
    return all_articles

def export_json(articles, output):
    p = Path(output)/"articles.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(articles, ensure_ascii=False, indent=2))
    console.print(f"[blue]JSON:[/blue] {p}")

def export_csv(articles, output):
    p = Path(output)/"articles.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    fields = ["title","url","source","published_at","summary","scraped_at"]
    with open(p,"w",newline="",encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for a in articles: w.writerow({k:a.get(k,"") for k in fields})
    console.print(f"[blue]CSV:[/blue] {p}")

def export_sqlite(articles, output):
    p = Path(output)/"articles.db"
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE IF NOT EXISTS articles(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,url TEXT,source TEXT,published_at TEXT,summary TEXT,scraped_at TEXT)")
    for a in articles:
        con.execute("INSERT INTO articles(title,url,source,published_at,summary,scraped_at) VALUES(?,?,?,?,?,?)",
                    (a["title"],a["url"],a["source"],a["published_at"],a["summary"],a["scraped_at"]))
    con.commit(); con.close()
    console.print(f"[blue]SQLite:[/blue] {p}")

@click.group()
def cli():
    """african-news-scraper — Async scraper for African football news"""

@cli.command()
@click.option("--keywords",default="",help="Comma-separated keywords")
@click.option("--export",default="json",type=click.Choice(["json","csv","sqlite","all"]))
@click.option("--output",default="output",help="Output directory")
def run(keywords, export, output):
    """Scrape African football news."""
    kw = [k.strip() for k in keywords.split(",") if k.strip()]
    console.print(f"[bold cyan]african-news-scraper[/bold cyan] | keywords={kw or 'all'} | export={export}")
    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), transient=True) as p:
        task = p.add_task("Scraping...", total=None)
        articles = asyncio.run(scrape_all(kw))
        p.update(task, completed=True)
    if not articles:
        console.print("[yellow]No articles found.[/yellow]"); return
    table = Table(title=f"Found {len(articles)} articles")
    table.add_column("Title",style="bold"); table.add_column("Source"); table.add_column("Published")
    for a in articles[:10]: table.add_row(a["title"][:55]+"...", a["source"], a["published_at"][:10])
    console.print(table)
    if export in ("json","all"): export_json(articles, output)
    if export in ("csv","all"): export_csv(articles, output)
    if export in ("sqlite","all"): export_sqlite(articles, output)
    console.print(f"[bold green]Done![/bold green] {len(articles)} articles saved.")

if __name__ == "__main__":
    cli()
