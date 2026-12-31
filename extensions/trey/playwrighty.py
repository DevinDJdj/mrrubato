#library to manage web interaction.  
#>pip install playwright
#>playwright install
#>pip install asyncio
import asyncio
import random
from urllib.parse import parse_qs, urlparse

from languages import video
from playwright.async_api import async_playwright
from playwright_stealth import Stealth


from playwright.sync_api import sync_playwright, Page


#standard libraries
import logging
import os
import time
import sys
import threading
import psutil
import datetime

import json

#Local imports
sys.path.insert(0, 'c:/devinpiano/') #config.json path
sys.path.insert(1, 'c:/devinpiano/music/') #config.py path Base project path
import config 

logger = logging.getLogger(__name__)

from extensions.trey import chromaz

page_cache = [] # this should include history of pages each time.  
#array of arrays with {query, page, body, links, title, reader_queue, sim_queue, reader_stop_event}
bookmarks = [] #list of {url, [total_read, total_read]}
aliases = {} #url to alias map..
mybrowser = None
myplaywright = None
mycontext = None
mytranscriber = None
engine_urls = []
engine_names = []
last_link_clicked_time = time.time()
current_cache = -1 #current cache page we are on.
video_playing = False
playback_rate = 1.0
is_skipping = False

screen_position = (0,0,0,0) #x,y,width,height
last10 = [] #last 10 bookmark URLs for preloading.

def load(qapp=None, transcriber=None):
    """Load the Playwright library and initialize the browser."""
    global mybrowser
    global myplaywright
    global mycontext
    global screen_position
    global mytranscriber
    if transcriber is not None:
        mytranscriber = transcriber

    logger.info('Loading Playwright library')

    logger.info('Initializing Chromaz')
    #chromaz.init_chromaz() #persist=True?  dont need to initialize..

    if qapp is not None:
        #connect to signals
        primary_screen = qapp.primaryScreen()
        screens = qapp.screens()
        xval = 0
        yval = 0
        width = 0
        height = 0
        for i, s in enumerate(screens):
            x = s.geometry().width()*s.devicePixelRatio()
            y = s.geometry().height()*s.devicePixelRatio()
            if (s.name() != primary_screen.name()):
                logger.info(f'PScreen {i}: {s.name()} - PSize: {s.size()}')
                width = x
                height = y
            else:
                xval += x
#                yval += y
        screen_position = int(xval), int(yval), int(width), int(height)
        #screen_position = (s.geometry().x(), s.geometry().y(), s.geometry().width(), s.geometry().height())

#    open_browser()
    return 0

def get_url(cacheno=-1):
    """Get URL from the cached page."""
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if cacheno < len(page_cache) and 'page' in page_cache[cacheno]:
        return page_cache[cacheno]['page'].url
    else:
        logging.warning(f'Cache number {cacheno} out of range or not initialized')
        return ""
    
def get_text(cacheno=-1, total_read=0, duration=5):
    """Get text from the cached page starting at total_read offset."""
    global current_cache
    duration = int(duration)
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        body = page_info['body']
        if (total_read > len(body)):
            total_read = (len(body) - duration*12)
        if (total_read - duration*12 < 0):
            total_read = duration*12
            
        
        text_chunk = body[total_read-duration*12:total_read]
        return text_chunk
    else:
        logging.warning(f'Cache number {cacheno} out of range')
        return "", total_read




def get_links(cacheno=-1, text_offset=0):
    """Get link offset from the cached page based on text offset."""
    global current_cache
    ret = []
    links = []
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    linkno = 0
    if cacheno > -1 and cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        links = page_info['links']
        for i, link in enumerate(links):
            if 'offset' in link and link['offset'] <= text_offset:
                linkno = i
    else:
        logging.warning(f'Cache number {cacheno} out of range')

#    for i in range(min(linkno-10, 0), linkno):
#        ret.append(links[i])
    #just pass entire list to selector..
    ret = links[:]
    return ret

#text_offset is how far into the text we are.  link_offset is which link to click relative to that we want to click.
#usually this will be 0 or -1 to go back one link.

def get_link_number(cacheno=-1, text_offset=0, link_offset=0):
    """Get link from the cached page based on text offset and link offset."""
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache

    if cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        page = page_info['page']
        url = page.url
        links = page_info['links']
        linkno = 0
        for i, link in enumerate(links):
            if 'offset' in link and link['offset'] <= text_offset:
                linkno = i
        if (link_offset != 0 and linkno + link_offset >= 0 and linkno + link_offset < len(links)):
            linkno += link_offset
        

#        while (linkno < len(links)-1 and (links[linkno]['href'].startswith(url + "#") or links[linkno]['href'].startswith('#'))):
            #for now skip internal links.  
            #really want to jump to this text location..
#        linkno += 1            
        return linkno
    else:
        logging.warning(f'Cache number {cacheno} out of range')
    return -1


def is_internal_link(linkno, cacheno=-1):
    links = page_cache[cacheno]['links']
    orig_url = page_cache[cacheno].get('orig_url', '')
    url = page_cache[cacheno]['page'].url
    if (linkno < len(links)-1 and (links[linkno]['href'].startswith(url + "#") or links[linkno]['href'].startswith(orig_url+"#") or links[linkno]['href'].startswith('#'))):
        return True
    else:
        return False


def get_current_offset(url, cacheno):
    if cacheno > -1 and cacheno < len(page_cache):
        if url in page_cache[cacheno]['current_offset']:
            return page_cache[cacheno]['current_offset'][url]
        else:
            return get_bookmark(url, cacheno)
    return 0

def open_link(link=''):
    a = read_page(link) #need to get content for this link and read it. 
    #this should open up the page, then we can read aloud if we want..
    if (isinstance(a, tuple)):
      from extensions.trey.trey import pause_reader, resume_reader, stop_audio, speak
      pause_reader()
      body_text, link_data, page, cacheno = a
      lang = detect_language(cacheno)
      #need better in page location management..
      #should be updated if location included in link
      total_read = get_current_offset(page.url, cacheno)
      alt_text = page_cache[cacheno]['alt_text']
      q2, q3, stop_event = speak(body_text, link_data, alt_text, total_read, lang, cacheno) #add offset to skip until where we were.)
      set_reader_queue(q2, q3, stop_event, cacheno)
      resume_reader()


def click_link(cacheno, text_offset, link_offset=0, open_new_tab=False):

    global current_cache
    global last_link_clicked_time
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache

    if (text_offset < 0):
        text_offset = 0
    

    """Click a link on a cached page."""
    if cacheno < len(page_cache):
        linkno = get_link_number(cacheno, text_offset, link_offset)
        if (linkno < 0):
            return False

        page_info = page_cache[cacheno]
        links = page_info['links']
        page = page_info['page']

        if (is_internal_link(linkno, cacheno)):
            #find href and return offset of this text..
            logger.info(f'Link {linkno} is an internal link, jumping to it in page')
            logger.info(f'Internal URL: {links[linkno]["href"]}')
            id = links[linkno]['href'].split('#')[-1]
            internal_info = page.locator(f"#{id}")
            lines = page_info['body'].split('\n')
            inner_text = internal_info.inner_text()
            #jump to here in page temporarily.. 

            try:
                internal_info.scroll_into_view_if_needed()
                #move to here or not?  
            except Exception as e:
                logging.error(f'Error scrolling to internal link: {e}')
            return inner_text
        
        logger.info(f"Clicking on {links[linkno]['href'] if linkno < len(links) else 'No link'}")

        if linkno < len(links) and linkno >= 0:
            link = links[linkno]
            href = link['href']
            if href:
                #is internal link?
                
                
                logging.info(f'Clicking link: {link['text']} {link['offset']} \n#{href}')
                logging.info(f'\n<!-- \noffset {text_offset} \n{page_info['body'][text_offset-50:text_offset+50]} \n-->\n')

                if open_new_tab:
                    page = page.context.new_page()
                    page.goto(href)
                    #insert at head..
                    page_cache.insert(0, {'url': page_info['url'], 'page': page, 'body': page_info['body'], 'links': page_info['links'], 'title' : page_info['title'], 'current_locator': None, 'last_total_read': 0, 'last_line': 0})

                else:
                    if ('reader_stop_event' in page_info and page_info['reader_stop_event'] is not None):
                        page_info['reader_stop_event'].set() #stop any reading.
                    logger.info(f'Using existing tab to go to {href}')
                    last_link_clicked = time.time()
                    return read_page(href, cacheno) #use same tab
                return True
            else:
                logging.warning(f'Link {linkno} has no href')
        else:
            logging.warning(f'Link number {linkno} out of range')
    else:
        logging.warning(f'Cache number {cacheno} out of range')
    return False


def get_snippet(text, total_read, snippet_length=100):
    newline = text.rfind('\n', 0, total_read)
    if (newline < 1):
        newline = total_read
    if (newline > len(text)):
        newline = total_read
    text = text[newline:newline+snippet_length]
    text = text.replace('\n','  ')
    text = text.replace('\t',' ')
    return text.strip()


def get_unique_url(url):
    #for now just return url, but could potentially parse out more info here.  
    if (url.find('youtube.com') > -1):
        deadparam = url.split('&')[-1] #remove extra params for youtube links.
        if (deadparam.startswith('index=')):
            url = url.replace('&' + deadparam, '')
    return url

def transcribe_bookmark(url, cacheno=-1, transcriber=None, name="hotkeys", remove=False):
    if (transcriber):
        if (remove):
            remove_bookmark(url)
            transcriber.write(name, "Remove Bookmark", {
            'URL': url
            })  
            return
#        page = get_ppage(cacheno)
#        url = page.url
        total_read = 0
        global bookmarks
        url = get_unique_url(url)
        logger.info(f"Getting Bookmark for {url}")
        found_item = next(filter(lambda item: item.get("url") == url, bookmarks), None)
        video_no = 0
        video_pos = -1
        body_length = page_cache[cacheno]['length'] if cacheno >=0 and cacheno < len(page_cache) else 0
        if (found_item is not None):
            total_read = found_item['total_read'][0]
            video_no = found_item['video_no'] if 'video_no' in found_item else 0
            video_pos = found_item['video_pos'] if 'video_pos' in found_item else -1
        else:
            total_read = update_page_offset()

        text = get_snippet(page_cache[cacheno]['body'], total_read) if cacheno >=0 and cacheno < len(page_cache) else ""

        if (url != "" and url != "about:blank"):     
            alias = get_alias(url)   

            transcriber.write(name, "Add Bookmark", {
            'URL': url,'ALIAS': alias, 'TOTAL_READ': total_read,':': total_read, 'BODY_LENGTH': body_length,'TEXT': text, '&&': text, 'VIDEO_NO': video_no, 'VIDEO_POS': video_pos, 
            '**': transcriber.current_topic, '***': transcriber.current_book
            })  



def get_bookmarks(url, cacheno=-1):
    global bookmarks
    url = get_unique_url(url)
    logger.info(f"Getting Bookmarks for {url}")
    found_item = next(filter(lambda item: item.get("url") == url, bookmarks), None)
    if (found_item is not None):
        return found_item['total_read']
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (page_cache[cacheno]['current_offset'] is not None and url in page_cache[cacheno]['current_offset']):
        return [ page_cache[cacheno]['current_offset'][url] ]
    
    return []


def get_bookmark(url, cacheno=-1):
    global bookmarks
    url = get_unique_url(url)
    logger.info(f"Getting Bookmark for {url}")
    found_item = next(filter(lambda item: item.get("url") == url, bookmarks), None)
    if (found_item is not None):
        return found_item['total_read'][0]
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (page_cache[cacheno]['current_offset'] is not None and url in page_cache[cacheno]['current_offset']):
        return page_cache[cacheno]['current_offset'][url]
    
    return 0


def get_bookmark_at_index(index):
    #only positive for now.  
    global bookmarks
    if (index >= 0 and index < len(bookmarks)):
        return bookmarks[index]
    return None

def remove_bookmark_at_index(index):
    #only positive for now.  
    global bookmarks
    if (index >= 0 and index < len(bookmarks)):
        bookmarks.pop(index)
        return True
    return False

def remove_bookmark(url):
    global bookmarks
    url = get_unique_url(url)
#    logger.info(f"Removing bookmark for {url}")
    found_item = next(filter(lambda item: item.get("url") == url, bookmarks), None)
    if (found_item is not None):
        bookmarks.remove(found_item)
        return True
    return False

def add_bookmark(url, total_read, text="", video_pos=-1):
    global bookmarks
    url = get_unique_url(url)
#    logger.info(f'Adding bookmark for {url} at offset {total_read} from {len(bookmarks)} bookmarks')
    found_item = next(filter(lambda item: item.get("url") == url, bookmarks), None)
    body_length = page_cache[current_cache]['length'] if current_cache >=0 and current_cache < len(page_cache) else 0
    if (found_item is not None): 
        if (body_length > 0 and body_length < 800): #should be 0 for uninitialized..
            return -1 #no bookmark for error or empty pages, quick fix..
        found_item['total_read'].insert(0, total_read)
        found_item['text'].insert(0, text)
        video_pos = video_pos if video_pos >= 0 else (found_item['video_pos'] if 'video_pos' in found_item else -1)
        found_item['video_pos'] = video_pos
        bookmarks.remove(found_item)
        bookmarks.insert(0, found_item)
#        logger.info(f'Updated existing bookmark for {url}\n {found_item}')
    else:
        found_item = {'url': url, 'total_read': [total_read], 'length': body_length, 'text': [text], 'video_no': 0, 'video_pos': video_pos}
        bookmarks.insert(0, found_item)
#        logger.info(f'Added new bookmark for {url} at offset {total_read}\n {found_item}')
#        bookmarks.append({'url': url, 'total_read': [total_read], 'length': body_length})
    return 0


def get_skip_from_offset(offset=0, cacheno=-1):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        body = page_info['body']
        url = page_info['page'].url
        current_offset = page_info['current_offset'][url] if url in page_info['current_offset'] else 0
        orig_line_no = body.count('\n', 0, current_offset) + 1
        print(f'Current offset: {current_offset}, line number: {orig_line_no}')
        line_no = body.count('\n', 0, offset) + 1
        print(f'Target offset: {offset}, line number: {line_no}')
        positions = page_info.get('found_positions', [])
        total = len(positions)
        current_tofind = page_info.get('current_tofind_index', -1)
        return line_no - orig_line_no-2, current_tofind, total #-1 to start at previous line
    else:
        logging.warning(f'Cache number {cacheno} out of range')
        return -1, -1, -1
    
def pprev(text, cacheno=-1):
    return pnext(text, cacheno, direction=-1)

def pnext(text, cacheno=-1, direction = 1):
    global current_cache
    print(f"searching for next occurrence of text: {text}")
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if cacheno >= 0 and cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        page = page_info['page']
        body = page_info['body']
        current_offset = page_info['current_offset'][page.url] if page.url in page_info['current_offset'] else 0
        if (page_info['tofind'] != text):
            print(f"Text to find changed from {page_info['tofind']} to {text}, calling pfind")
            return pfind(text, cacheno)


        positions = page_info.get('found_positions', [])
        current_index = page_info.get('current_tofind_index', -1)
        if (current_index < 0 or current_index >= len(positions)):
            if (len(positions) > 0):
                for i, pos in enumerate(positions):
                    if pos > current_offset:
                        break
                    current_index = i
                else:
                    current_index = 0 if direction == 1 else len(positions) - 1
            else:
                return -1

        if (direction == 1):
            page_info['current_tofind_index'] = current_index + 1
        else:
            page_info['current_tofind_index'] = current_index - 1
        if (current_index >= len(positions)):
            current_index = 0
        if (current_index < 0):
            current_index = len(positions) - 1
            
        logger.info(f'Finding text: {text} at offset {positions[current_index]}')
        #jump to this link in page.  if we have repetitive text, can potentially be problematic..
        ftext = body[positions[current_index]: positions[current_index]+len(text)*2]
        locator = page.get_by_text(ftext, exact=True)
        if (locator.count() == 0):
            boo = 1
        else:
            try:
                locator.scroll_into_view_if_needed()
                logger.info(f'Jumping to text: {ftext} at offset {positions[current_index]}')
                print(f"Jumped to text: {ftext} at offset {positions[current_index]}")
            except Exception as e:
                logger.error(f"Error scrolling to text: {e}")
        return positions[current_index]
    return -1

def pfind(text, cacheno=-1):
    #find in page top level header with this text.  
    #get the line number where we see this text.  
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    print(f"searching for text: {text} in page cache {cacheno}")

    if cacheno >= 0 and cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        page = page_info['page']
        body = page_info['body']
        #find all instances..
        positions = []

        # Iterate over all non-overlapping matches
        import re
        for match in re.finditer(text, body, re.IGNORECASE):
            positions.append(match.start()) # Get the starting index of the match
                    
        page_info['found_positions'] = positions
        page_info['tofind'] = text
        if len(positions) == 0:
            logger.info(f'No occurrences of text: {text} found')
            print(f"Could not find text: {text} in page")
            page_info['current_tofind_index'] = -1
            return -1
        page_info['current_tofind_index'] = 0
        offset = positions[ page_info['current_tofind_index'] ] if len(positions) > 0 else -1
        return pnext(text, cacheno)

    return -1

def find_last(link_offset=1, cacheno=-1, text_offset=-1):
    """Go back to the previous page in the current cache."""
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (link_offset == 0):  #go back one for default case.  
        link_offset = -1
    if cacheno >= 0 and cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        page = page_info['page']
        links = page_info['links']
    
        if (text_offset > 0):
            #find and jump to this link.  
            linkno = 0
            for i, link in enumerate(links):
                if 'offset' in link and link['offset'] <= text_offset:
                    linkno = i
            if (link_offset != 0):
                linkno += link_offset

            if linkno < len(links) and linkno >= 0:
                link = links[linkno]
                #jump to this link in page.  
                try:
                    page.locator("text='" + link['text'] + "'").scroll_into_view_if_needed()
                    logging.info(f'Jumping to link: {link['text']} {link['offset']} \n#{link['href']}')
                    return 0
                except Exception as e:
                    logging.error(f"Error scrolling to link: {e}")
                    return -1
    return -1

def go_back(num=1, cacheno=-1):
    """Go back to the previous page in the current cache."""
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (num == 0):  #go back one for default case.  
        num = 1
    if cacheno >= 0 and cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        page = get_ppage(cacheno)
        for _ in range(num):
            page.go_back()
        if ('reader_stop_event' in page_info and page_info['reader_stop_event'] is not None):
            page_info['reader_stop_event'].set() #stop any reading.
        logger.info(f'Using existing tab to go to {page.url}')
        return read_page(page.url, cacheno) #use same tab

        logging.info(f'Went back to previous page in cache {current_cache}')
        body_text, link_data = get_page_details(page)
    #        await page.close()
    #        await browser.close()
        cacheno = cache_page(page.url, page, body_text, link_data, cacheno)
        current_cache = cacheno
        if (page.url not in page_cache[cacheno]['current_offset']): #really shouldnt happen?  
            page_cache[cacheno]['current_offset'][page.url] = 0


        return body_text, link_data, page, cacheno
    else:
        logging.warning(f'No valid current cache to go back in')
        return False


def thread_load_last10():
    for url in last10:
        read_page(url) #preload last 10 bookmarks.            
        try: 
            b = get_bookmark(url)
            if (b > 0 and b < len(page_cache[0]['body'])):
                temptext = page_cache[0]['body'][b:b+40]
                select_pre_text_range(page_cache[0]['page'], "*", temptext) #use 40 char for now

            #wait
            time.sleep(0.5)  #wait a bit need better solution..
            pause_video() #pause any videos on these pages.
            #but dont read..
        except Exception as e:
            logger.error(f'!!load last 10 error {url}\n!!{e}')

def open_browser():
    global mybrowser
    global myplaywright
    global screen_position
    if mybrowser is None:
        myplaywright = sync_playwright().start()
        
        user_data_dir = os.path.join(config.get_data_folder(), 'playwright_user_data')
        args = [
                "--disable-blink-features=AutomationControlled", 
                "--disable-extensions-except=C:/devinpiano/music/extensions/handsfree",
                "--load-extension=C:/devinpiano/music/extensions/handsfree"
                ]
        

#        args = ["--disable-blink-features=AutomationControlled"]
        x = screen_position[0]
        y = screen_position[1]
        w = screen_position[2]
        h = screen_position[3]
        #f"--window-position={x_position},{y_position}", "--window-size=1000,800"
        args.append(f"--window-position={x},{y}")
        args.append(f"--window-size={int(w*0.75)},{int(h*0.75)}")
#        args.append("--start-maximized")
        logger.info(f'Launching browser at position {x},{y} size {w}x{h}')
#        mybrowser = myplaywright.chromium.launch(headless=False, args=args)  
        #no_viewport combo with window-size..
        mybrowser = myplaywright.chromium.launch_persistent_context(user_data_dir, headless=False, args=args, no_viewport=True)
#        mybrowser = myplaywright.chromium.launch_persistent_context(headless=False, args=args, no_viewport=True)
        mybrowser.on("disconnected", browser_disconnected_handler)

        #load last 10
        logger.info(f'Preloading last 10 bookmark URLs: {last10}')
        print(f'Last 10 bookmark URLs: {last10}')   
        #cant use thread, bc of playwright's sync context
        thread_load_last10()
        #thread = threading.Thread(target=thread_load_last10)
        #thread.start()
        #for url in last10:
        #    read_page(url) #preload last 10 bookmarks.            
        #    #wait
        #    time.sleep(0.5)  #wait a bit need better solution..
        #    pause_video() #pause any videos on these pages.
        #    #but dont read..

#        async with Stealth().use_async(async_playwright()) as p:
#            browser_type = p.chromium
#            mybrowser = await browser_type.launch(headless=False, args=args)  
    return mybrowser


def save_screenshot(cacheno=-1, lang="video"):
    page = get_ppage(cacheno)
    now = datetime.datetime.now()
    folder = f'../transcripts/{lang}/' 
    fname = f'{now.strftime('%Y%m%d_%H%M%S')}.png'
    if (page is not None):
        page.screenshot(path=folder + fname)
        return folder + fname

def close_tab(cacheno=-1):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if cacheno >= 0 and cacheno < len(page_cache):
        page_info = page_cache.pop(cacheno)
        page = page_info['page']
        page.close()
        
        logger.info(f'Closed tab for cache {cacheno}')

        return True
    else:
        logging.warning(f'No valid current cache to close tab for')
        return False
    
def close_browser():
    #for now complete reset.  
    global mybrowser
    global myplaywright
    global mycontext
    global current_cache
    global page_cache
    if mybrowser is not None:
        mybrowser.close()
    mybrowser = None
    myplaywright = None
    mycontext = None
    current_cache = -1
    page_cache = []
    return 0

def get_stop_event(cacheno=-1):
    global current_cache
    if cacheno >= 0 and cacheno < len(page_cache):
        return page_cache[cacheno]['reader_stop_event']
    
    return None
def set_reader_queue(q2, q3, stop_event, cacheno=-1, total_read=0):
    global current_cache
    if cacheno < 0:
        cacheno = current_cache
    if cacheno >= 0 and cacheno < len(page_cache):
        page_cache[cacheno]['reader_queue'] = q2
        page_cache[cacheno]['sim_queue'] = q3
        page_cache[cacheno]['reader_stop_event'] = stop_event
        if (total_read > 0):
            q2.put(total_read) #jump in page..
        os.remove(f"./temp/{cacheno}/active.txt") if os.path.exists(f"./temp/{cacheno}/active.txt") else None


        return True


def get_p_context(cacheno=-1, direction=0, strictness=0, context_length=100000):
    global current_cache
    if (cacheno < 0):
      cacheno = current_cache

    url = page_cache[cacheno]['page'].url
    offset = page_cache[cacheno]['current_offset'][url]

    end_offset = offset
    start_offset = end_offset - context_length
    if (direction > 0):
      start_offset = end_offset
      end_offset = start_offset + context_length
    if (start_offset < 0):
      start_offset = 0
    if (end_offset > len(page_cache[cacheno]['body'])):
      end_offset = len(page_cache[cacheno]['body'])

    context = page_cache[cacheno]['body'][start_offset:end_offset]


    return context, start_offset, end_offset

def get_ppage(cacheno=-1, activate=True): #get playwright page from cacheno

    if cacheno >= 0 and cacheno < len(page_cache):
        page = page_cache[cacheno]['page']
        if activate:
            activate_tab(cacheno)
    else:
        browser = open_browser()
        global mycontext
        if mycontext is None:
            mycontext = browser     #browser.new_context()
        all_tabs: list[Page] = mycontext.pages
        all_tabs.reverse()
        orig = all_tabs[current_cache] if len(all_tabs) > current_cache else None
        if (cacheno > -1 and len(all_tabs) > cacheno):
            page = all_tabs[cacheno]
        else:   
            page = mycontext.new_page()
            if (orig):
                orig.bring_to_front()
                #jump to page location while waiting..
            if (len(page_cache) == 0):
                mycontext.pages[0].close() #close the default blank page if we are creating a new one.
            

    return page

def find_nth_occurrence(main_string, sub_string, n):
    """
    Finds the index of the nth occurrence of a substring within a main string.

    Args:
        main_string (str): The string to search within.
        sub_string (str): The substring to find.
        n (int): The desired occurrence number (1 for the first, 2 for the second, etc.).

    Returns:
        int: The starting index of the nth occurrence of the substring,
             or -1 if the nth occurrence is not found.
    """
    if n <= 0:
        return -1  # Invalid occurrence number

    start_index = 0
    occurrence_count = 0

    while occurrence_count < n:
        index = main_string.find(sub_string, start_index)
        if index == -1:
            return -1  # Substring not found enough times
        
        occurrence_count += 1
        if occurrence_count == n:
            return index
        
        start_index = index + len(sub_string) # Start searching after the found occurrence

    return -1 # Should not be reached if n > 0 and occurrence_count is handled correctly


def set_speed(speed=-1, cacheno=-1):
    global current_cache
    global video_playing
    global playback_rate
    total_read = 0
    if (speed < 0):
        speed = playback_rate
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']
    speed = round(speed, 1)
    #more complex with multiple video controls..
    page.evaluate("""() => {
        const video = document.querySelector('video');
        if (video) {
            video.playbackRate = """ + str(speed) + """;
        }
    }""")
    playback_rate = speed
    logger.info(f'Set video playback speed to {speed}x')

def toggle_fullscreen(cacheno=-1):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']
    #more complex with multiple video controls..
    page.evaluate("""() => {
        const video = document.querySelector('video');
        if (video) {
            if (!document.fullscreenElement) {
                video.requestFullscreen();
            } else {
                document.exitFullscreen();
            }
        }
    }""")


def skip_video(cacheno=-1, seconds=0, multiplier=1):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']

    #more complex with multiple video controls..
    page.evaluate("""([seconds, multiplier]) => {
        const video = document.querySelector('video');
        if (video) {
            if (multiplier > 10){
                multiplier = video.duration/10;
            }
            video.currentTime += seconds * multiplier;
        }
    }""", [seconds, multiplier])
    return 0


def get_feedback_offset(cacheno=-1):
    pos = get_video_position(cacheno)
    length = get_video_length(cacheno)
    if (pos >= 0 and length > 0):
        return pos, length

    total_read = update_page_offset()

    length = get_page_length()
    return total_read/10, length/10 #convert to seconds, assuming 10 chars per second for easy calculation


    

def get_video_length(cacheno=-1, videono=0):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']

    #more complex with multiple video controls..
    length = page.evaluate("""([video_no]) => {
        const video = document.querySelector('video');
        if (video) {
            return video.duration;
        }
        return -1;
    }""", [videono])
    return length

def get_video_position(cacheno=-1, videono=0):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']

    #more complex with multiple video controls..
    secs = page.evaluate("""([video_no]) => {
        var timeInSeconds = 0;
        const video = document.querySelector('video');
        if (video) {
            // Get the current time in seconds
            return video.currentTime;
                
        }
        return -1;
    }""", [videono])

    return secs



def pause_video(cacheno=-1, transcriber=None):
    global current_cache
    global video_playing
    total_read = 0
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']

    #more complex with multiple video controls..
    try:
        page.evaluate("""() => {
            const video = document.querySelector('video');
            if (video) {
                video.pause();
            }
        }""")
        video_playing = False

        url = page.url
        url = get_unique_url(url)

        if (transcriber is not None): #only transcribe if user pauses..

            found_item = next(filter(lambda item: item.get("url") == url, bookmarks), None)
            video_no = found_item['video_no'] if found_item is not None and 'video_no' in found_item else 0
            secs = get_video_position(cacheno, video_no)

            if (secs >= 0):
                if (found_item is not None):
            #        found_item['video_no'] = 0 #for now just support one video per page, but could potentially extend to multiple.
                    found_item['video_pos'] = round(secs) # Store the actual video position
                else:
                    found_item = {'url': url, 'total_read': [0], 'length': 0, 'text': [""], 'video_no': video_no, 'video_pos': round(secs)}
                    bookmarks.insert(0, found_item)
                transcribe_bookmark(url, cacheno, transcriber, "hotkeys")
    except Exception as e:
        logger.error(f"Error pausing video: {e}")

    return 0


def get_video_transcript(cacheno=-1):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return None
    page = page_cache[cacheno]['page']
    url = page.url
    #do we have a video ID?  
    parsed_url = urlparse(url)

    video_id = parse_qs(parsed_url.query).get("v", [None])[0]    
    from youtube_transcript_api import YouTubeTranscriptApi    
    if "youtube.com" in url and video_id is not None:
        try:
            transcript = YouTubeTranscriptApi.get_transcript(video_id)
            return transcript
        except Exception as e:
            logger.error(f"Error fetching transcript for video {video_id}: {e}")
    elif "netflix.com" in url:
        # Implement Netflix transcript fetching logic here if available
        pass
    return ""
    #more complex with multiple video controls..

def skip_ad(cacheno=-1):
    global current_cache
    total_read = 0
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']
    #more complex with multiple video controls..
    page.evaluate("""
                () => {
                    const skipButton = document.querySelector('.ytp-skip-ad-button, .ytp-skip-ad-button-legacy');
                    if (skipButton) {
                        skipButton.click();
                    }
                }""")
    logger.info(f'Skipped ad for {page.url}')
    return 0

def play_video(cacheno=-1):
    global current_cache
    total_read = 0
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']
    url = page.url
    url = get_unique_url(url)
    found_item = next(filter(lambda item: item.get("url") == url, bookmarks), None)
    video_no = found_item['video_no'] if found_item is not None and 'video_no' in found_item else 0
    secs = found_item['video_pos'] if found_item is not None and 'video_pos' in found_item else 0
    logger.info(f'Playing video for {url} starting at {secs} seconds')
    #pass start time for video if we have it in bookmarks.
    if found_item is not None and 'video_pos' in found_item and found_item['video_pos'] >= 0:
        page.evaluate("""([secs]) => {
            const video = document.querySelector('video');
            if (video) {
                video.currentTime = secs;
            }
        }""", [secs])
    #more complex with multiple video controls..
    page.evaluate("""([video_no]) => {
        const video = document.querySelector('video');
        if (video) {
            video.play();
        }
    }""", [video_no])
    global video_playing
    video_playing = True
    return 0


def get_page_details(page):

    body_text = ""
    link_data = []
    alt_text_data = []
    last_link = None
    idx = 0
    logger.info(f'Getting page details for: {page.url}')
    #page.set_default_timeout(1000)
    try:
        """
        links_locator = page.locator('a')
        for i in range(links_locator.count()):
            link_element = links_locator.nth(i)
            href = link_element.get_attribute('href')
            text_content = link_element.text_content()
            bb = link_element.bounding_box()
            if href != last_link and href !="" and text_content is not None and text_content.strip() != '':
                idx += 1
                link_data.append({'href': href, 'text': text_content, 'bbox': bb, 'index': idx})        
                last_link = href
        """
        link_data = page.evaluate("""() => {
            const links = Array.from(document.querySelectorAll('a'));
            return links.map((link, index) => {
                const rect = link.getBoundingClientRect();
                return {
                    href: link.href,
                    text: link.innerText,
                    bbox: {
                        x: rect.x,
                        y: rect.y,
                        width: rect.width,
                        height: rect.height
                    },
                    index: index
                };
            });
        }""")

        #remove single char links..
        link_data = [link for link in link_data if link['text'] and link['href'] and len(link['text'].strip()) > 1 and len(link['href'].strip()) > 1]
        alt_text_data = page.evaluate("""() => {
            const images = Array.from(document.querySelectorAll('img'));
            return images.map((img, index) => {
                const rect = img.getBoundingClientRect();
                return {
                    src: img.src,
                    alt: img.alt,
                    bbox: {
                        x: rect.x,
                        y: rect.y,
                        width: rect.width,
                        height: rect.height
                    },
                    index: index
                };
            });
        }""")

        logger.info(f'Got {len(link_data)} Links for: {page.url}')
#        print(link_data)
        logger.info(f'Got {len(alt_text_data)} Alt Text for: {page.url}')
#        print(alt_text_data)

        body = page.locator('body')
        for i in range(body.count()):
            body_element = body.nth(i)

            body_text += body.inner_text()
#        print(body_text)
        logger.info(f'Got Body for: {page.url}')

        #iterate through and add offset for the link content
        #should create multiple links if multiple same text. For now we just get the last offset.  
        link_text_count = {}
        link_last_offset = {}
        offset_found = 0
        offset_notfound = 0
        for link in link_data:
            if link['text'] and link['href']:
                nth = link_text_count.get(link['text'], 0) + 1
                link_text_count[link['text']] = nth
                offset = find_nth_occurrence(body_text, link['text'], nth)
                link_last_offset[link['text']] = offset
                if (offset == -1):
#                    print(f"Could not find link text in body: {link['text']}")
                    offset_notfound += 1
                else:
                    offset_found += 1
                link['offset'] = offset

            else:
                #print("Link with missing text or href")
                link['offset'] = -1
        #sort by offset.  
        link_data = [link for link in link_data if link.get('offset', -1) != -1]
        link_data.sort(key=lambda x: x.get('offset'))
        #print(link_data)
        logger.info(f'Got page details with {len(body_text)} characters and {len(link_data)} links')
        logger.info(f'Found offsets for {offset_found} links, could not find offsets for {offset_notfound} links')

        #combine_lines
        body_text = combine_lines(body_text)
        body_text = '$$TITLE=' + page.title() + '\n' + body_text


        return body_text, link_data, alt_text_data
    except Exception as e:

        logging.error(f'Error getting page details: {e}')
        return body_text, link_data, alt_text_data


def combine_lines(body_text):
    lines = body_text.splitlines()
    maxlen = max(len(line) for line in lines) if lines else 0
    logger.info(f"Max line length: {maxlen}")
    logger.info(f"Total number of lines: {len(lines)}")
    combined_lines = []
    current = ""
    if (maxlen <= 250):
        for line in lines:
            #handle archive.org style line breaks with '¬' character
            current = current.rstrip()  # Remove trailing whitespace
            if current.endswith('¬'):
                current = current[:-1]  # Remove the '¬' character
            else: 
                current += " "  
            current += line
            if (line.strip() == ""):
                combined_lines.append(current)
                current = ""
            elif (len(current) > 700 and line.strip().endswith(('.', '!', '?'))):
                combined_lines.append(current)
                current = ""
            elif (len(current) > 1000):
                combined_lines.append(current)
                current = ""
        if current:
            combined_lines.append(current)
        logger.info(f"Combined lines: {len(combined_lines)}")
        return '\n'.join(combined_lines)
    return body_text

def browser_disconnected_handler(cacheno):
    logger.info(f"Browser disconnected")
    close_browser()

    return 0
def console_handler(cacheno):
    with open(f"./temp/{cacheno}/console.log", "w", encoding="utf-8") as f:
        f.write("")  # clear the file initially
    def log_console_message(msg):
        page = get_ppage(cacheno, False)
        print(f"#{page.title()}\n{msg.type.ljust(7, ' ')}:\t{msg.text}")
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.f")[:-3]
        log_line = f"[{timestamp}] [{msg.type.upper()}] {msg.text}\n"
        with open(f"./temp/{cacheno}/console.log", "a", encoding="utf-8") as f:
            f.write(log_line)
    return log_console_message

def frame_navigated_handler(cacheno):
    def handle_frame_navigated(frame):
        page = get_ppage(cacheno, False)
        url = page.url
        logger.info(f"#{url}\n#{frame.url}")
#        if (url != frame.url):
#            read_page(frame.url, cacheno=cacheno)
        print(f"#{page.title()}\nFrame navigated to URL: {frame.url}")
    return handle_frame_navigated

def get_line(cacheno=-1, total_read=0):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache



    if (total_read <= page_cache[cacheno]['last_total_read']): #reset to start..
        page_cache[cacheno]['last_line'] = 0
    last_line = page_cache[cacheno]['last_line'] if 'last_line' in page_cache[cacheno] else 0
    for i, line_offset in enumerate(page_cache[cacheno]['line_offsets'][last_line:], start=last_line):
        if line_offset['offset'] <= total_read:
            last_line = i
        else:
            break
    return last_line

def get_scroll_amount(cacheno, total_read):
    start_line = page_cache[cacheno]['last_line']
    end_line = get_line(cacheno, total_read)
    last_total = page_cache[cacheno]['last_total_read'] if 'last_total_read' in page_cache[cacheno] else 0
    page_cache[cacheno]['last_total_read'] = total_read
    line_diff = end_line - start_line
    scrollbypixels = 10
    scrollheight = page_cache[cacheno]['page'].evaluate("document.documentElement.scrollHeight")
    if (page_cache[cacheno]['line_offsets'][start_line]['scroll'] > 0 and page_cache[cacheno]['line_offsets'][end_line]['scroll'] > 0):
        scrollbyamount = page_cache[cacheno]['line_offsets'][end_line]['scroll'] - page_cache[cacheno]['line_offsets'][start_line]['scroll']
    elif isinstance(scrollbypixels, (int, float)) and scrollbypixels > -50 and scrollbypixels < 50 and line_diff != 0: 
        #assume miscalculation if too high/low..
        scrollbypixels = scrollheight / len(page_cache[cacheno]['line_offsets'])
        scrollbyamount = int(scrollbypixels*line_diff)
    else:
        scrollbypixels = scrollheight/len(page_cache[cacheno]['body']) #pixel per char..
        scrollbyamount = (total_read-last_total)*(scrollbypixels/2) #scrolling too quickly..
    logging.info(f'Scroll by amount: {scrollbyamount} {scrollbypixels} for line diff: {line_diff} total read: {total_read}')
    page_cache[cacheno]['last_line'] = end_line
    return scrollbyamount


def select_pre_text_range(page, pre_selector, search_string):
    # 3. Use evaluate to find, select, and scroll to it via JavaScript
    #only do this if we are not in a skip state, otherwise we will lose our selection.
    if is_skipping:
        return False
    page.evaluate("""
        ({selector, text}) => {
            //const element = document.querySelector(selector);
            //if (!element) return false;
            
            // Clear any existing selections
            const selection = window.getSelection();

            // 1. Save all current selection ranges
            const savedRanges = [];
            for (let i = 0; i < selection.rangeCount; i++) {
                savedRanges.push(selection.getRangeAt(i).cloneRange());
            }            

            selection.removeAllRanges();
            
            // Use the browser's built-in window.find to locate, highlight, and scroll
            // parameters: (string, caseSensitive, backwards, wrapAround, wholeWord, searchInFrames, showDialog)
            const found = window.find(text, false, false, true, false, false, false);
            

            // 3. If it fails, restore the previous selection
            if (!found) {
                selection.removeAllRanges();
                for (const range of savedRanges) {
                    selection.addRange(range);
                }
            }
            return found;

        }
    """, {"selector": pre_selector, "text": search_string})

def get_page_length(cacheno=-1):
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return -1
    page = page_cache[cacheno]['page']
    return len(page_cache[cacheno]['body'])


def update_page_offset(cacheno=-1, total_read=0):
    if (last_link_clicked_time is not None and time.time() - last_link_clicked_time < 1):
        #if we have clicked a link in the last second, we may be in the process of navigating to a new page, so skip updating the offset for now to avoid conflicts.
        return -1
    global current_cache, video_playing

    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        return total_read
    q2 = page_cache[cacheno]['reader_queue']
    url = page_cache[cacheno]['page'].url




        
#    print("Updating page offset for URL:", url)
    while (q2 is not None and not q2.empty()):
        total_read = q2.get() #get current link number.  
        #set offset
        page_cache[cacheno]['current_offset'][url] = total_read
        if ('last_total_read' in page_cache[cacheno] and total_read < page_cache[cacheno]['last_total_read']):
            page_cache[cacheno]['last_total_read'] = total_read
        
        if (random.random() < 0.01):
            logging.info(f'Updated page offset for URL: {url} to {total_read}')

    if (total_read > 0):
        found_item = next(filter(lambda item: item.get("url") == url, bookmarks), None)
        if (found_item is not None):
            #this is temporary info, how to distinguish temporary vs permanent bookmarks?  
            found_item['total_read'].insert(0, total_read)

        if ('last_total_read' not in page_cache[cacheno]): #somewhere not initialized?  
            page_cache[cacheno]['last_total_read'] = 0
            page_cache[cacheno]['last_line'] = 0
        if (page_cache[cacheno]['last_total_read'] == 0 or page_cache[cacheno]['last_total_read'] + 100 < total_read):

            try:
                #this only gets exact matches, probably what we want, so we dont jump around the page too much.
                #ideally detect the correct link based on location..
                temptext = page_cache[cacheno]['body']

                offset = total_read
                temptext = temptext[offset-50: offset]
                #find text in the page..

                #some problems with multiple results..
                current_locator = page_cache[cacheno].get('current_locator', None)

                #will need to expand to include other elements like div, span, etc.  for now just p.
#                locator = page_cache[cacheno]['page'].locator(f"p:has-text({json.dumps(temptext)})") #not getting results all the time..
                locator = page_cache[cacheno]['page'].locator(f"p").filter(has_text=temptext)
                if (locator.count() == 1):
                    if (current_locator is None or locator.text_content() != (current_locator['text'])):
                        if (random.random() < 0.1): #log only half the time to reduce noise
                            logging.info(f'--{locator.text_content()[:50]}')
                        if current_locator is not None:
                            current_locator['locator'].evaluate("el => el.style.backgroundColor = 'rgba(0, 0, 0, 0.05)'")

                        try:
                            locator.scroll_into_view_if_needed()
                            box = locator.bounding_box()
                            if (box and box['y'] < 200): #gone too far up..stay near center..
                                page_cache[cacheno]['page'].evaluate("window.scrollBy(0, -200)")
                            elif (box and box['y'] > 600 and box['height'] < 400): #gone too far down..stay near center..
                                page_cache[cacheno]['page'].evaluate("window.scrollBy(0, 200)")
                        except Exception as e:
                            logging.error(f"Error scrolling locator into view: {e}")
                        page_cache[cacheno]['current_locator'] = {'inner_html': locator.inner_html(), 'text': locator.text_content(), 'locator': locator, 'total_read': total_read}
                        locator.evaluate("el => el.style.backgroundColor = 'rgba(0, 0, 0, 0.1)'")
                        page_cache[cacheno]['last_line'] = get_line(cacheno, total_read)         
                        #not efficient..
                        select_pre_text_range(page_cache[cacheno]['page'], "p", temptext)

#                        locator.evaluate("el => el.setSelectionRange(0, el.textContent.length)", )
                    elif locator.text_content() == (current_locator['text']):
                        amount_read = total_read - current_locator['total_read']
                        select_pre_text_range(page_cache[cacheno]['page'], "p", temptext)                        
#                        logging.info(f'Amount read since last update: {amount_read}')
#                        last_newline = current_locator['text'].rfind('. ', max(amount_read-100, 0), amount_read)
#                        if (last_newline != -1):
#                            amount_read = last_newline + 1
    #                    logging.info(f'Amount read since last update: {amount_read}')
#                        newText = current_locator['text'][:amount_read] + " --> " + current_locator['text'][amount_read:]
#                        current_locator['text'] = newText
#                        locator.evaluate(f"(el) => el.textContent = {json.dumps(newText)}")

    #                    logging.info(f'Locator text matches current locator text: {locator.text_content()}')
                elif (locator.count() > 1):
                    logging.info(f'---{locator.first.text_content()[:50]}')
                    try:
                        locator.first.scroll_into_view_if_needed()
                        locator.first.evaluate("el => el.style.backgroundColor = 'rgba(0, 0, 0, 0.1)'")
                        page_cache[cacheno]['last_line'] = get_line(cacheno, total_read)                                            
                    except Exception as e:
                        logging.error(f"Error scrolling first locator into view: {e}")

                else: #assume we have moved some since last 
                    #cant highlight <pre> component, pretty rough https://archive.org/stream
                    #pages without any links will be difficult to keep location correct.  Also no highlighting..
#                    scrollbyamount = get_scroll_amount(cacheno, total_read)
#                    logger.info(f'Scroll {scrollbyamount} for text: {temptext[:50]}')
#                    page_cache[cacheno]['page'].evaluate(f"window.scrollBy(0, {scrollbyamount})")
                    
                    select_pre_text_range(page_cache[cacheno]['page'], "*", temptext[:40]) #use 40 char for now

            except Exception as e:
                logging.error(f'Error locating text: {temptext} - {e}')

        #scroll to link..
        linkno = get_link_number(cacheno, total_read, 0) #update link offsets.
        if (linkno >= 0):
            page = page_cache[cacheno]['page']
            links = page_cache[cacheno]['links']
            #update scroll location even if we dont have a new link.. every 10?  
            if ((linkno != page_cache[cacheno].get('current_link', -1) and linkno < len(links) and linkno >= 0)):
                # or page_cache[cacheno].get('last_total_read', links[linkno]['offset']) <= total_read-100): 
                page_cache[cacheno]['current_link'] = linkno
                #jump if we have read too much or have a new link.
                link = links[linkno]
                futurelink = links[linkno+2] if (linkno + 2 < len(links)) else None
                try:
                    if link is not None:
                        #try partial match
                        locator = page.get_by_role("link", name=link['text'])
                        if (locator.count() == 1):
#                            locator.highlight()
                            try:
                                locator.scroll_into_view_if_needed()
                                logging.info(f'---{locator.text_content()[:50]}')
                                locator.evaluate("el => el.style.backgroundColor = 'rgba(0, 0, 0, 0.3)'")
                                page_cache[cacheno]['last_line'] = get_line(cacheno, total_read)                                                    
                            except Exception as e:
                                logging.error(f"Error scrolling to link: {e}")
                        if (linkno > 0):
                            plink = links[linkno-1]
                            locator = page.get_by_role("link", name=plink['text'])
                            if (locator.count() == 1):
    #                            locator.highlight()
#                                locator.scroll_into_view_if_needed()
#                                logging.info(f'---{locator.text_content()[:50]}')
                                #set back to more normal highlight..
                                locator.evaluate("el => el.style.backgroundColor = 'rgba(0, 0, 0, 0.15)'")
#                    if (locator.bounding_box() is not None and locator.bounding_box().get('height', 400) < 400):
#                        locator.highlight() #dont highlight the whole page..

#                    page.locator("a:has-text('" + link['text'] + "')").scroll_into_view_if_needed()
                    logging.info(f'Updated page scroll to link: {link["text"]} {link["offset"]} \n#{link["href"]}')
                except Exception as e:
                    jumped = False
                    #dont log all partial match failures..
                    logging.error(f'Error scrolling to link: {link["text"]} - {e}')


    if (url in page_cache[cacheno]['current_offset']):
        total_read = page_cache[cacheno]['current_offset'][url]
    else:
        total_read = 0

    return total_read

#use for scroll calculations..
def get_line_offsets(body_text):
    offsets = []
    current_offset = 0
    for line in body_text.splitlines(True):
        offsets.append({'scroll': 0, 'offset': current_offset})
        current_offset += len(line)
    return offsets

def cache_page(url, page, body_text, link_data, cacheno=-1):
    line_offsets = get_line_offsets(body_text)
    if cacheno >= 0 and cacheno < len(page_cache):
        page_cache[cacheno] = {'timestamp': time.time(), 'url': url, 'page': page, 'current_offset': page_cache[cacheno].get('current_offset', {url: 0}), 'body': body_text, 'line_offsets': line_offsets, 'links': link_data, 'title' : page.title(), 'reader_queue': page_cache[cacheno].get('reader_queue', None), 'sim_queue': page_cache[cacheno].get('sim_queue', None), 'reader_stop_event': page_cache[cacheno].get('reader_stop_event', None)}            
    else:
        #set new pages to head.. now = 0
        page_cache.insert(0, {'timestamp': time.time(), 'url': url, 'page': page, 'current_offset': {url: 0}, 'body': body_text, 'line_offsets': line_offsets, 'links': link_data, 'title' : page.title(), 'reader_queue': None, 'sim_queue': None, 'reader_stop_event': None})
        cacheno = 0
    return cacheno


    
def get_bookmark_list():
    global bookmarks
    info = ""
    for i, bm in enumerate(bookmarks):

        info += f"$$BOOKMARK{i}=URL:{bm['url']} OFFSET:{bm['total_read'][0]} LENGTH:{bm['length']}\n"
        if (i >= 9):
            break #only first 10 for now.
    return info

def get_browser_info():
    #get current open tabs and URLs
    global current_cache
    info = ""
    if (current_cache >=0 and current_cache < len(page_cache)):
        page = page_cache[current_cache]['page']
        context = page.context
        pages = context.pages
        info += f"$$TABS={len(pages)}\n"
        for i, p in enumerate(pages):
            #wait for load state
            p.wait_for_load_state("domcontentloaded", timeout=1000)
            info += f"$$TAB{i}={p.title()}\n"
            info += f"$$TABURL{i}={p.url}\n"

    info += get_bookmark_list()
    return info


#move here, get language detection, duplicate function, but easier to do here..
def detect_language2(text):
    from fast_langdetect import LangDetector, LangDetectConfig

    # Create a configuration with your custom model path
    config = LangDetectConfig(
        custom_model_path="./models/fast-langdetect/lid.176.bin",  # Path to local model file
    #    disable_verify=True                         # Skip MD5 verification if needed
    )

    # Initialize the detector with the manual configuration
    detector = LangDetector(config)

    # Detect language
    result = detector.detect(text)
    # Output: Detected Language: fr (Confidence: 0.9824)

    if (len(result) == 0):
        return 'en'  # default to English if detection fails
    return result[0]['lang']


def detect_language(cacheno=-1):
    """Detect the language of the cached page."""
    global current_cache
    if (cacheno < 0 or cacheno >= len(page_cache)):
        cacheno = current_cache
    if cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        page = page_info['page']
        lang = page.evaluate("() => document.documentElement.lang")
        logging.info(f'Detected language: {lang} for URL: {page.url}')
        if not lang:
            lang = detect_language2(page_info['body'])
        return lang
    else:
        logging.warning(f'Cache number {cacheno} out of range')
        return ""

def activate_tab(cacheno=0):
    global current_cache
    if cacheno > -1 and cacheno < len(page_cache):
        page_info = page_cache[cacheno]       
        page = page_info['page']
        current_cache = cacheno
        page.bring_to_front()
        logging.info(f'--activate_tab [{cacheno},{page.url}]')
        return True
    else:
        logging.warning(f'!!activate_tab [{cacheno}]\nCache number {cacheno} out of range')
        return False  

def add_alias(url, alias):
    if (alias):
        key = sys.intern(url)
        aliases[key] = alias

def get_alias(url):
    key = sys.intern(url)
    return aliases.get(key, "")


def get_alias_url(url):
    urlloc = [x for x in url.split(':')]
    loc = urlloc[-1] if (len(urlloc) > 1 and urlloc[-1].isdigit()) else 0
    url = ':'.join(urlloc[:-1]) if (len(urlloc) > 1 and urlloc[-1].isdigit()) else url
    aliasurl = [x.strip() for x in url.split('|')]
    alias = aliasurl[0] if len(aliasurl) > 1 else ""
    url = aliasurl[-1]
    return alias, url, int(loc)

def read_page(url, cacheno=-1):
    global current_cache
    global mytranscriber
    """Search the web for a query using Playwright."""
    #fix relative URLs.  
    # Implement the web search logic here
    # This is a placeholder implementation

#    if (cacheno < 0 or cacheno >= len(page_cache)):
#        cacheno = current_cache
#check for existing.  
    loc = 0
    if (url !=''):
        #adding some info to get in same line.. not too elegant.
        alias, url, loc = get_alias_url(url)

        if (alias != ""):
            add_alias(url, alias)
        found_item = next((item for item in page_cache if item.get('url') == url), None)
        if found_item is not None and found_item.get('timestamp', 0) + 3600 > time.time(): #cache for 1 hour for now.
            logging.info(f'#{url}\nURL already in cache and valid, returning cached page')
            cacheno = page_cache.index(found_item)
            if (loc > 0):
                page_cache[cacheno]['current_offset'][url] = loc
                logging.info(f"Set page offset to {loc}")
            activate_tab(cacheno)
            return found_item['body'], found_item['links'], found_item['page'], page_cache.index(found_item)
        elif found_item is not None:
            logging.info(f'#{url}\nURL already in cache but expired, refreshing page')
            cacheno = page_cache.index(found_item)
    page = get_ppage(cacheno) #gets new page if -1

    logging.info(f'Getting: {url}')

    base = page.url
    if (base.startswith('http')):
        parsed_base = base.split('/')
        base = parsed_base[0] + '//' + parsed_base[2]

    if url.startswith('/') and base is not None:
        url = base + url
    
    if (url != '' and not url.startswith('http')): #for now only http/https
        #bad URL
        logging.warning(f'Bad URL: {url}')
        return "", [], page, cacheno

    if (url != ''):
        try:
            res = page.goto(url, wait_until="domcontentloaded")
            if (res and not res.ok):
                logging.warning(f'Failed to navigate to URL: {url}')
        except Exception as e:
            logging.error(f'Error navigating to URL: {url} - {e}')
            return "", [], page, cacheno
    orig_url = page.url
    logging.info(f'Page loaded: {page.url}')
    body_text, link_data, alt_text_data = get_page_details(page)

    page.bring_to_front() #only after loaded..
#        await page.close()
#        await browser.close()

    #pull prev offset if exists.  
    prev_offsets = {}
    if (cacheno >=0 and cacheno < len(page_cache) and page_cache[cacheno] is not None and 'current_offset' in page_cache[cacheno]):
        prev_offsets = page_cache[cacheno]['current_offset']

    cacheno = cache_page(url, page, body_text, link_data, cacheno)
    current_cache = cacheno
    
#    page_cache[cacheno]['current_offset'] = prev_offsets
    page_cache[cacheno]['length'] = len(body_text)
    page_cache[cacheno]['alt_text'] = alt_text_data
    page_cache[cacheno]['orig_url'] = orig_url

    if (page.url not in page_cache[cacheno]['current_offset'] or page_cache[cacheno]['current_offset'][page.url] == 0):
        #get previous bookmark offset.

        page_cache[cacheno]['current_offset'][page.url] = get_bookmark(page.url)
        logging.info(f"Got Bookmark {page_cache[cacheno]['current_offset'][page.url]}")

    if (loc > 0):
        page_cache[cacheno]['current_offset'][url] = loc
        logging.info(f"Set page offset to {loc}")

    page_cache[cacheno]['page'].bring_to_front()
    logging.info(f'Cached page {cacheno} for URL: {url}')


    #listen for errors.  
    page.on('pageerror', lambda exception: logger.error(f'!!#{page.url}\n{exception}'))
    # Listen for all console log events        
    page.on("console", console_handler(cacheno))

    page.on("framenavigated", frame_navigated_handler(cacheno))

    trans = get_video_transcript(cacheno)
    page_cache[cacheno]['video_transcript'] = trans

#    mytranscriber.add_page(body_text, page.url) #read book?  
    #try separate handling for temporary data..
    #need lang handling here..
    chromaz.add_data(mytranscriber.current_topic, body_text, page.url)
    chromaz.add_data(mytranscriber.current_book, body_text, page.url)
    
    return body_text, link_data, page, cacheno

def handle_page_error(exc):
    print(f"Page crashed or threw an unhandled exception: {exc}")

def get_engines():
    global engine_names
    if (len(engine_names) == 0):
        engine_names = ["Bing", "Wikipedia", "YouTube", "Bing", "DuckDuckGo", "Ecosia", "Google News", "Bing News", 
                        "Wikipedia (JA)", "YouTube (JA)", "Google News", "PeerTube"]
    return engine_names

def get_engine(engine=0):
    global engine_names
    if (len(engine_names) == 0):
        engine_names = ["Bing", "Wikipedia", "YouTube", "Bing", "DuckDuckGo", "Ecosia", "Google News", "Bing News", 
                        "Wikipedia (JA)", "YouTube (JA)", "Google News", "PeerTube"]
    """Get the name of the search engine based on its index."""
    enginename = engine_names[engine] if engine >=0 and engine < len(engine_names) else engine_names[0]

    return enginename

def search_web(query, engine=0, cacheno=-1):
    """Search the web for a query using Playwright."""
    global engine_urls
    logging.info(f'Searching the web for: {query}')
    # Implement the web search logic here
    # This is a placeholder implementation
    if (len(engine_urls) == 0):
        #populate
        engine_urls = ["https://www.bing.com/search?q=", #0=default
                       "https://en.wikipedia.org/w/index.php?search=", #1=wiki
                       "https://www.youtube.com/results?search_query=", #2=youtube
                       "https://www.bing.com/search?q=", #3=bing (default)
                       "https://duckduckgo.com/?q=", #4=duckduckgo
                       "https://www.ecosia.org/search?q=", #5=ecosia
                       "https://news.google.com/search?q=", #6=google news
                       "https://www.bing.com/news/search?q=", #7=bing news
                       "https://ja.wikipedia.org/w/index.php?search=", #8=japanese wikipedia different language wikipedia for testing.
                       "https://www.youtube.com/results?hl=ja&&gl=JP&search_query=", #9=japanese youtube different language wikipedia for testing.
                       "https://news.google.com/search?q=", #10=google news
                       "https://peertube.tv/search?search="] #11=peertube peertube search for comparison.  
    baseurl = engine_urls[engine] if engine >=0 and engine < len(engine_urls) else engine_urls[0]


    print(f"Using search engine {engine}")

    url = f"{baseurl}{query}"
    body_text, link_data, page, cacheno = read_page(url, cacheno)

    return body_text, link_data, page, cacheno


def main():
    logging.basicConfig(filename='trey.log', 
        format='%(asctime)s %(levelname)-8s %(message)s',
        level=logging.INFO,
        datefmt='%Y-%m-%d %H:%M:%S')

    with sync_playwright() as p:
        for browser_type in [p.chromium, p.firefox, p.webkit]:
            browser = browser_type.launch()
            page = browser.new_page()
            page.goto('http://playwright.dev')
            page.screenshot(path=f'example-{browser_type.name}.png')
            browser.close()

    text, links, page, cacheno = search_web("What is the capital of France?")  

    
if __name__ == "__main__":
    #asyncio.run(main())
    main()
