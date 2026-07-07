import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        page = await b.new_page()
        await page.goto('https://people.cctv.com/', timeout=30000)
        await page.wait_for_timeout(3000)  # wait for JS to render
        html = await page.content()
        print(f'Rendered HTML: {len(html)} chars')
        # Extract all links
        links = await page.eval_on_selector_all('a', 'els => els.map(e => ({href: e.href, text: e.textContent.trim()}))')
        cctv_links = [l for l in links if 'cctv.com' in l['href'] and len(l['text']) >= 6]
        print(f'CCTV links: {len(cctv_links)}')
        for l in cctv_links[:10]:
            print(f'  {l["text"][:50]} -> {l["href"][:80]}')
        await b.close()

asyncio.run(main())
