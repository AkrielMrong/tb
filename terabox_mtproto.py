from pyrogram import Client, filters
from pyrogram.types import Message
import requests
import re
import os
import time
import asyncio
import aiohttp

# --- CONFIGURATION ---
API_ID = 1227887  # Replace with your API ID
API_HASH = ""  # Replace with your API Hash
BOT_TOKEN = ""  # Replace with your Bot Token

app = Client("terabox_session", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Create a downloads directory if it doesn't exist
if not os.path.exists("downloads"):
    os.makedirs("downloads")

async def progress_bar(current, total, message, text):
    """Simple progress bar for downloading and uploading."""
    percentage = current * 100 / total
    progress = f"{text}: {percentage:.1f}% ({current / (1024*1024):.1f}MB / {total / (1024*1024):.1f}MB)"
    try:
        # Update every 5 seconds to avoid flooding
        if int(percentage) % 10 == 0:
             await message.edit_text(progress)
    except:
        pass

def get_terabox_info(url):
    """Extracts metadata and dlink from TeraBox share link."""
    try:
        match = re.search(r's/1?([a-zA-Z0-9\-_]+)', url)
        if not match: return None
        surl = match.group(1)
        
        # Using a public API mirror that often provides working dlinks
        # If this mirror fails, we'd need a more complex way to get the dlink
        api_url = f"https://www.terabox.app/share/list?surl={surl}"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36',
            'Referer': 'https://www.terabox.app/'
        }
        
        response = requests.get(api_url, headers=headers, timeout=10)
        data = response.json()
        
        if data.get('errno') == 0 and data.get('list'):
            file = data['list'][0]
            return {
                'name': file.get('server_filename'),
                'size': int(file.get('size', 0)),
                'dlink': file.get('dlink'),
                'surl': surl
            }
    except Exception as e:
        print(f"Metadata Error: {e}")
    return None

async def download_file(url, filename, status_msg):
    """Downloads the file from the given URL."""
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            if response.status != 200:
                return None
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded_size = 0
            file_path = os.path.join("downloads", filename)
            
            start_time = time.time()
            last_update = 0
            
            with open(file_path, 'wb') as f:
                async for chunk in response.content.iter_chunked(1024 * 1024): # 1MB chunks
                    if chunk:
                        f.write(chunk)
                        downloaded_size += len(chunk)
                        
                        # Update progress every 3 seconds
                        if time.time() - last_update > 3:
                            await progress_bar(downloaded_size, total_size, status_msg, "📥 Downloading")
                            last_update = time.time()
            
            return file_path

@app.on_message(filters.command("start"))
async def start_cmd(client, message: Message):
    await message.reply_text(
        "🚀 **TeraBox Downloader Bot**\n\n"
        "Send me any TeraBox or TeraShareLink, and I will download it and send the file back to you!\n"
        "Maximum file size: 2GB (Telegram limit)."
    )

@app.on_message(filters.text & ~filters.command(["start"]))
async def handle_link(client, message: Message):
    url = message.text
    if "terabox" in url or "terasharelink" in url:
        status = await message.reply_text("🔎 **Fetching file details...**")
        
        info = get_terabox_info(url)
        
        if not info or not info.get('dlink'):
            await status.edit("❌ **Could not get direct download link.**\nThis often happens with private or expired links.")
            return

        filename = info['name']
        dlink = info['dlink']
        size_mb = info['size'] / (1024 * 1024)

        if size_mb > 2000:
            await status.edit(f"❌ **File too large ({size_mb:.2f} MB).**\nTelegram limit is 2GB.")
            return

        await status.edit(f"📂 **File:** `{filename}`\n⚖️ **Size:** `{size_mb:.2f} MB`\n\n⏳ **Starting download...**")
        
        try:
            file_path = await download_file(dlink, filename, status)
            
            if not file_path or not os.path.exists(file_path):
                await status.edit("❌ **Download failed.** The server might have blocked the connection.")
                return

            await status.edit(f"📤 **Download complete! Uploading to Telegram...**")
            
            # Use progress callback for upload
            last_update = [0] # List to keep it mutable in nested function
            async def upload_progress(current, total):
                if time.time() - last_update[0] > 3:
                    await progress_bar(current, total, status, "📤 Uploading")
                    last_update[0] = time.time()

            await message.reply_document(
                document=file_path,
                caption=f"✅ **Downloaded successfully!**\n\n📂 `{filename}`\n⚖️ `{size_mb:.2f} MB`",
                progress=upload_progress
            )
            
            await status.delete()
            
            # Clean up local file
            if os.path.exists(file_path):
                os.remove(file_path)
                
        except Exception as e:
            await status.edit(f"❌ **An error occurred:** `{str(e)}`")
            if 'file_path' in locals() and os.path.exists(file_path):
                os.remove(file_path)
    else:
        await message.reply_text("⚠️ Please send a valid TeraBox link.")

if __name__ == "__main__":
    print("MTProto Downloader Bot started...")
    app.run()
