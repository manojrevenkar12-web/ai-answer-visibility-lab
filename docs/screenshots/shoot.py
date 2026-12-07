"""Console screenshots. Needs `npx vite preview --port 4340` running in web/."""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

OUT = Path(__file__).parent


async def main(url: str = "http://localhost:4340/") -> None:
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome") if "--chrome" in sys.argv else await p.chromium.launch()
        page = await b.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        await page.goto(url)
        await page.wait_for_selector("#vis-title")
        await page.wait_for_timeout(500)
        box = await page.locator(".vis__frame svg").bounding_box()
        await page.mouse.move(box["x"] + box["width"] * 0.62, box["y"] + box["height"] / 2)
        await page.locator(".vis").screenshot(path=OUT / "visibility.png")
        await page.screenshot(path=OUT / "overview.png", full_page=True)
        await b.close()


if __name__ == "__main__":
    asyncio.run(main())
