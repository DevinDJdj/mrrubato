import logging
from extensions.trey import synth, speech
from languages._meta import _BOOK, _META, selector
import languages.helpers.timewindow as timewindow

from PIL import Image
from io import BytesIO
import win32con
import time
from datetime import datetime, timedelta
import shutil

import languages.helpers.transcriber as transcriber
#from server.login.app import index

import extensions.trey.playwrighty as playwrighty


logger = logging.getLogger(__name__)

class book:
  #define action for some sequences.  
  def __init__(self, config, qapp=None, startx=0):

    self.config = config
    self.transcriber = None #current_topic set by mykeys for now
    self.qapp = qapp
    self.func = None
    self.cmd = None
    self.qr = "" #info for QR message
    self.qr_queue = None

    self.startx = startx
    self._bbox = [0,0,0,0] #for now just use this for all functions that need a bbox.  This is left, top, right, bottom.  We can also use this for screen toggle to indicate where the screen overlay should be.
    self.bbox = [100,200,100,200]   
    self.bbox_aftertouch = [400,500,400,500] #just start here, or from last bbox.  Load from settings..
    self.geo = None
    self.name = "book"
    self.keybot = 50 #
    self.mid = 60 #middle C for bbox calc
    self.keyoffset = 2 #offset within octave mapping
    self.maxseq = 10 #includes parameters
    self.callback = None
    self.transcript = ""
    self.feedbacknowstr = ""
    self.selectedtopic = None
    self.selectedbook = None
    self.selectedtopicindex = 0
    self.selectedbookindex = 0
    self.booklinkselectors = {} #book -> link list..
    self.booklinkselector = None
    self.ext_links = [] #currently selected link structure from book..
    self.ext_link_index = 0
    self.book_links = {}
    self.funcdict = {}
    self.suggestions = []
    self.transcripthistory = [] #store past transcripts for context.  This is not currently used for anything but could be used for context in future functions.
    self.topichistory = [] #store past topics for context.  This is not currently used for anything but could be used for context in future functions.
    self.ext_links = [] #currently selected link structure from book..
    self.timewindow = timewindow.timewindow(self) #for timeline functions, can also be used for general time tracking.  This is initialized here but can be reset by timeline if needed.
    self.bookmarks = {} #bookname: index in bookcontext
    self.lastcacheno = 100
    self.words = []


  def word(self, sequence=[]):
    """Word lookup."""
    
    cmd = ""
    sl = str(len(sequence))
    if (sl in self.config['languages'][self.name]):
      logger.info(f'Looking up sequence {sequence} in <<book>>')
      logger.info(self.config['languages'][self.name][sl])
      for k,v in self.config['languages'][self.name][sl].items():
        #check global first.  
        if (sequence == v):
          #can compare directly.  if strings, we do ','.join(self.sequence[-i:]) == v
          found = True
          cmd = k
          self.cmd = cmd
    return cmd

  def unload(self):
    #unload language specific data
    return 0
  
  def load(self, transcriber=None, qr_queue = None):

    #load language specific data
     #config overrides load_data by default.  
    if (transcriber is not None):
      self.transcriber = transcriber
    if (qr_queue is not None):
      self.qr_queue = qr_queue

    if hasattr(self, 'load_data'):
      self.load_data()
    else:
      logger.info(f'!! <{self.__class__.__name__}> No Data')
      print(f'!! <{self.__class__.__name__}> No Data')  
    return 0


  def load_ext_links(self, st=None, et=None):
    #load 6 months of book topics..
    book = self.transcriber.read('book', datetime.fromtimestamp(st), datetime.fromtimestamp(et), './book/')
    logger.info(f'Loaded {len(book)} book transcripts from ./book/')
    #load external links for book from book transcripts.  
    self.ext_links = []
    self.book_links = {} #reset book links so they reload..
    self.ext_link_index = 0
    self.alltopics = {}
    linkcnt = 0
    for c in book:
      if (c['_']=='#'):
        linkcnt += 1
        self.ext_links.append(c)
        if (c['**'] not in self.alltopics):
          self.alltopics[c['**']] = {'#': [], '..': c['..'], ':': -1} #for now just link info..
        self.alltopics[c['**']]['#'].append(c)
        self.alltopics[c['**']][':'] += 1 #for now represents topic link index..


    self.ext_links.sort(key=lambda x: x['..'], reverse=True)
    logger.info(f'External link info: {self.ext_link_index} / {len(self.ext_links)} {self.ext_links[self.ext_link_index] if self.ext_link_index < len(self.ext_links) else "N/A"}')
    logger.info(f'Loaded {len(self.ext_links)} links from book transcripts, across {len(self.alltopics)} topics. Link count: {linkcnt}')
    self.booklinkselector = selector(self.ext_links)

    if (st is not None and et is not None):
      logger.info(f'{self.alltopics}')

  def load_transcript(self):
    #load commands from config into funcdict
    allcmds = self.transcriber.read(self.name, None, None) #default 7 days
    logger.info(f'Loaded {len(allcmds)} command transcripts for {self.name}')
    #load commands from config into funcdict

    #load in case not done..
    if (not self.transcriber.allbooks):
      self.transcriber.allbooks = self.transcriber.open_books() #open book files for writing topics.
    numtopics = 0
    #use 1 day in future as well, since we start 1 day in past..
    self.load_ext_links(self.transcriber.timewindow.getTime(-180*86400), self.transcriber.timewindow.getTime(1*86400)) #load 6 months of book topics..



    return 0
  
  def load_data(self):

    #load language specific data into the config.  
    default = {
      "2": {
         "Show Book": [50,48], #show book check
         "Pause": [50,49], #pause check
         "Unpause": [50,51], #unpause check
      },
      "3": {
        "Help": [50,52,51], #show help for check commands
        "Comment": [50,54, 55], #record comment
        "Select Book": [50,53,57], #open topic
        "Select Topic": [50,54,57], #open topic
        "Read Link": [50,52,57], #read link on page, need to add link reading to book context first.
#        "Select Bookmark": [53,58,57], #try to correlate
        "Ask": [50,52,48], #ask book for info
        "Generate": [50,56,57], #no flags for now
        "Regenerate": [50,56,58], #no flags for now
        "Accept": [50,56,60], #no flags for now
        "Reject": [50,56,55] #no flags for now

      },
    }
    if (self.name in self.config['languages']):
      logger.info(f'Merging existing {self.name} config')
      #need logic to iterate and pick each one.  This is not working right.  
      default.update(self.config['languages'][self.name])
    else:
      logger.info(f'No existing {self.name} config found, creating new one')

    self.config['languages'][self.name] = default
    self.funcdict = {
      "Comment": "comment",
      "Help": "help",
      "Pause": "pause",
      "Unpause": "unpause",
      "Show Book": "show_book",
      "Select Book": "select_book",
      "Select Topic": "select_topic",
      "Set Book": "set_book",
      "Read Link": "read_link",
      "Ask": "ask",
      "_Ask": "_ask",
      "Generate": "generate",
      "Regenerate": "regenerate",
      "Accept": "accept",
      "Reject": "reject",
    }
    self.helpdict = {
      "Comment": {"help": "comment", "params": "None", "desc": f"Add comment to {self.name} timeline."},
      "Help": {"help": "help", "params": "None", "desc": f"Show {self.name} commands."},
      "Pause": {"help": "pause", "params": "None", "desc": f"Pause {self.name} playback."},
      "Unpause": {"help": "unpause", "params": "None", "desc": f"Unpause {self.name} playback."},
      "Show Book": {"help": "show_book", "params": "None", "desc": f"Show current book in {self.name}."},
      "Select Book": {"help": "select_book", "params": "None", "desc": f"Open current book in {self.name}."},
      "Select Topic": {"help": "select_topic", "params": "None", "desc": f"Open current topic in {self.name}."},
      "Set Book": {"help": "set book [book]", "params": "[book]", "desc": "Set book by name."},
      "Read Link": {"help": "read_link", "params": "[linkno]", "desc": f"Read link in book in {self.name}."},
      "Ask": {"help": "ask", "params": "&Query", "desc": f"Ask a question related to {self.name}."},
      "Generate": {"help": "generate", "params": "None", "desc": f"Generate content related to {self.name}."},
      "Regenerate": {"help": "regenerate", "params": "None", "desc": f"Regenerate content related to {self.name}."},
      "Accept": {"help": "accept", "params": "None", "desc": f"Accept content related to {self.name}."},
      "Reject": {"help": "reject", "params": "None", "desc": f"Reject content related to {self.name}."},

    }

    self.load_transcript()
    return 0  

  #act differently based on words in sequence.    
  def act(self, cmd, words=[], sequence=[], doact=True):
    self.words = words

    """ACT based on command and sequence."""
    if (not doact):
      if (len(sequence) == 1 and sequence[-1] == self.keybot):
        return 0
      elif (len(sequence) > 1 and sequence[-2:] == [self.keybot, self.keybot]):
        return 0
      else:
        return 1 #need more keys.

    logger.info("-> "+ cmd + " " + str(sequence))
    if (len(sequence) == 0 and "_" + cmd in self.funcdict):
      #run prefix command
      logger.info("-_> "+ cmd + " " + str(sequence))
      func = self.funcdict["_" + cmd]
      if hasattr(self, func):
        return getattr(self, func)(sequence)
      
    elif cmd in self.funcdict:
      logger.info("--> "+ cmd + " " + str(sequence))
      func = self.funcdict[cmd]
      #all require keybot at end.

      #this function called every time a key is pressed.


      if hasattr(self, func + "_"):
        #no return here..
        if getattr(self, func + "_")(sequence) > 0:
          #no function, run sequence through mk.key
          a = 0
        else:
          logger.info(f'--> {func}_')
          if (len(sequence) == 1 and sequence[-1] == self.keybot):
            a = 0 #continue logic and see if we need to end.  
          elif (len(sequence) > 1 and sequence[-2:] == [self.keybot, self.keybot]):
            a = 0 #continue logic and see if we need to end.
          else:
            return -len(sequence)-1 #indicate handled, can look for other words from what position

      if hasattr(self, func):
        if (len(sequence) == 1 and sequence[-1] == self.keybot):
          return getattr(self, func)(sequence[:-1])
        elif (len(sequence) > 1 and sequence[-2:] == [self.keybot, self.keybot]):
          return getattr(self, func)(sequence[:-2])
        else:
          return 1 #need more keys.
      else:
        logger.error(f"Function {func} not found in {self.__class__.__name__}")



      
    else:
      print(f"{self.funcdict}")
      logger.info(f"{self.funcdict}")
      logger.error(f"Command {cmd} not found in function maps")
      print(f"Command {cmd} not found in function maps")
    return -1
  

  def adjust_ext_link_index(self, idx):
    if idx+self.ext_link_index < 0:
      return 0
    elif (idx+self.ext_link_index) >= len(self.ext_links):
      return len(self.ext_links)-1
    else:
      return self.ext_link_index + idx

  def load_book_links(self, book, current_time=None):
    #st should be unique for all practical purposes..
    #not sure how to manage time selection..
    if (current_time is None):
      st = self.transcriber.getTime(-365)
      et = self.transcriber.getTime()
    else:
      st = datetime.fromtimestamp(current_time-self.transcriber.timewindow.window) if current_time is not None else None
      et = datetime.fromtimestamp(current_time+max(self.transcriber.timewindow.window, 86400)) if current_time is not None else None
    logger.info(f'Loading book links for {book} at time ({st} - {et})')
    if (book is not None and book in self.transcriber.allcmds and book not in self.book_links):
      mybook = self.transcriber.filter_books_recursive(book, start_time=st, end_time=et) #get all book commands for this book, filter by time if provided.
      logger.info(f'&& {mybook}')
      myarray = self.transcriber.relevant_book_array(mybook) #get list of books for selection.
      logger.info(f'{myarray}')
      ext_links = self.transcriber.get_all_of_type('#', myarray=myarray) #get all links for this book, filter by time if provided.
      ext_links = [l for l in ext_links if not l['&&'][0] == ':'] #filter repeat links..
      ext_links.sort(key=lambda x: x['..'], reverse=True) #sort so 0 index is now..
      #dont get continuation links.  

      logger.info(f'{ext_links}')
      self.book_links[book] = {'#': ext_links, ':': 0, '..': st} #store current time for this book so we can reload if time changes.
      ext_links = self.book_links[book]
      self.booklinkselectors[book] = selector(ext_links['#'])

    elif (book in self.book_links and self.book_links[book]['..'] != st):
      #reload links because time change.  
      mybook = self.transcriber.filter_books_recursive(book, start_time=st, end_time=et) #get all book commands for this book, filter by time if provided.  
      logger.info(f'&& {mybook}')
      myarray = self.transcriber.relevant_book_array(mybook) #get list of books for selection.
      logger.info(f'{myarray}')
      ext_links = self.transcriber.get_all_of_type('#', myarray=myarray)
      ext_links = [l for l in ext_links if not l['&&'][0] == ':'] #filter repeat links..
      ext_links.sort(key=lambda x: x['..'], reverse=True) #sort so 0 index is now..
      logger.info(f'{ext_links}')
      self.book_links[book] = {'#': ext_links, ':': 0, '..': st } #store current time for this book so we can reload if time changes.
      ext_links = self.book_links[book]
      self.booklinkselectors[book] = selector(ext_links['#'], self.booklinkselectors[book].currentindex if book in self.booklinkselectors else 0)
    elif (book in self.book_links):
      ext_links = self.book_links[book]
      logger.info(f'{ext_links}')
    else:
      ext_links = {'#': [], ':': 0, '..': st}
    logger.info(f'-- {len(ext_links["#"])} links from {book} at time {st}')
    return ext_links
  

  def get_ext_link_index(self, linkno=0, current_time=None, book=None, update=False):
    #find most recent link before current time.
    _isbook = True if book is not None else False
    book = book if book is not None else self.transcriber.current_book
    #should topic always be selected?  Not sure..
    if (_isbook):
      mylinks = self.load_book_links(book, current_time)
      if (len(mylinks['#']) > 0):
        index = mylinks[':']

        if update:
          if (index + linkno < 0):
            index = len(mylinks['#']) - 1 #wrap?
          elif (index + linkno >= len(mylinks['#'])):
            index = 0 #wrap?
          else:
            index += linkno
          mylinks[':'] = index
        return index, mylinks['#']
      else:
        return -1, []
      
    else:
      #not sure we need this full list..
      index = self.ext_link_index
      #adjust for time perhaps later..

      link = self.ext_links[index] if index >= 0 and index < len(self.ext_links) else None
      if (link is not None):
        #need to go back in time to find the most recent link before current time.

        if (update):
          if (index + linkno < 0):
            index = len(self.ext_links) - 1
          elif (index + linkno >= len(self.ext_links)):
            index = 0
          else:
            index += linkno
          self.ext_link_index = index
        return index, self.ext_links
      else:
        return -1, []

  def read_link_(self, sequence=[]):
    logger.info(f'> Read Link_ {sequence}')
    #need to get content for this link and read it.  For now just speak the link text, but ideally we would get the content of the link and read that instead.
    _booktopic = False
    t = None
    if (len(sequence) > 0):
      if (sequence[-1] == self.keybot): #dont adjust if keybot, 
        return 1
      if (sequence[0] == _META): #not sure this selection sequence is great..
        _booktopic = True        
      if (sequence[0] == _META+12): #use current time window..
        t = self.transcriber.timewindow.currenttime
      if (sequence[0] == _META and len(sequence)==1):
        _booktopic = True #dont adjust newidx
        linkno = 0
      else:
        linkno = sequence[-1] - self.mid
      if (len(sequence) > 1 and sequence[1] == _META+12):
        #use current time window..
        t = self.transcriber.timewindow.currenttime
    else:
      linkno = 0 #default to first link if no parameter provided.  This is not ideal but we need some way to trigger reading a link without audio input for link number for now.  We can add audio input for link number in future.

    index = 0
    links = []
    mylink = None
    vars = {}
    if (_booktopic):
      index, links = self.get_ext_link_index(linkno, t, self.transcriber.current_book) #book links only..
      mylink = self.booklinkselectors[self.transcriber.current_book].preselect(linkno)
      vars['#'] = mylink['&&']
      self.booklinkselectors[self.transcriber.current_book].get_vars(vars, entry='&&')

    else:
      index, links = self.get_ext_link_index(linkno, t) #global
      mylink = self.booklinkselector.preselect(linkno)
      vars['#'] = mylink['&&']
      self.booklinkselector.get_vars(vars, entry='&&')

    if (index != -1):
      link = links[index]
    else:
      logger.error(f'Invalid link number: {linkno}')
      return -1
    self.func = "Read Link_"
    #should make this more general.. send last ten links
    last15 = links[max(0, index-11):min(index+13, len(links))]
    last15.reverse()
    #does this match up with keys?  

    """
    start = 0
#    if len(self.ext_links) < 12:
#      start = 12 - len(self.ext_links) + self.ext_link_index + 1
    
    if len(links) - index < 12:
      start = 12 - len(links) + index + 1
    vars[':'] = index
    vars['link'] = links[index]['&&']

    for i, l in enumerate(last15):
      vars[f'{i+start}'] = l['&&']
    vars['linkno'] = linkno
    """

    self.set_qr(self.func, vars)


    return 1
  
  def read_link(self, sequence=[]):
    logger.info(f'> Read Link {sequence}')
    #try multi-select.  
    #topic, then link within topic.  For now just use current topic..
    #-1 to list all?
    linkno = 0
    _booktopic = False
    t = None
    if (len(sequence) > 0):
      if (sequence[0] == _META): #not sure this selection sequence is great..
        _booktopic = True        
      elif (sequence[0] == _META+12):
        t = self.transcriber.timewindow.currenttime
      if (sequence[0] == _META and len(sequence)==1):
        _booktopic = True #dont adjust newidx
      else:
        linkno = sequence[-1] - self.mid

      if (len(sequence) > 1 and sequence[1] == _META+12):
        #use current time window..
        t = self.transcriber.timewindow.currenttime
    else:
      linkno = 0 #default to first link if no parameter provided.  This is not ideal but we need some way to trigger reading a link without audio input for link number for now.  We can add audio input for link number in future.
    
    index = 0
    links = []
    mylink = None
    vars = {}
    if (_booktopic):
      index, links = self.get_ext_link_index(linkno, t, self.transcriber.current_book, update=True) #book links only..
      mylink = self.booklinkselectors[self.transcriber.current_book].select(linkno) if self.booklinkselectors.get(self.transcriber.current_book) else None


    else:
      index, links = self.get_ext_link_index(linkno, t, update=True) #global
      mylink = self.linkselector.select(linkno) if self.linkselector else None
    if (mylink):
      vars['#'] = mylink['&&']
      logger.info(f'#{mylink["&&"]}')
      self.open_link(mylink['&&'])
    else:
      logger.error(f'No link found for link number: {linkno}')

#    if (index != -1):
#      link = links[index]
#      logger.info(f'Reading link: {index} {link["&&"]}')
#      self.open_link(link['&&'])

#    else:
#      logger.error(f'Invalid link number: {linkno}')
#      return -1
    
    return 0
  
  def open_link(self, link=''):
    playwrighty.open_link(link)

  def _ask(self, sequence=[]):
    logger.info(f'> _Ask {sequence}')
    self.corrections = [] #reset corrections for this query.
    self.suggestions = [] #reset suggestions for this query.
    print("> _Ask called")
    #get audio input for query.  
    self.transcript = "" #reset transcript..
    at = speech.listen_audio(30, "ask.wav") #assume some more time for question..
    #at.join() #wait for it to finish.
    #have to just use some keys until this is done.  
    #need to return 1 to indicate we need more keys.
    #but this is only called once.  
    return 1

  def ask_(self, sequence=[]):
    from extensions.trey.speech import transcribe_now

    self.func = "ask_"

    
    lag = time.time()
    self.transcript = self.transcript + transcribe_now().replace('...', '') 

    vars = {'transcript': self.transcript}
    startidx = 12
    lag = time.time() - lag
    vars['...'] = lag
    self.set_qr(self.func, vars)


    return 1


  def ask(self, sequence=[]):
    logger.info(f'> Ask {sequence}')
    query = "What are you doing?"
    from extensions.trey.speech import transcribe_audio, transcribe_audio_whisper
#    self.transcript = transcribe_audio("ask.wav")
    self.transcript = transcribe_audio_whisper("ask.wav") #try whisper for better accuracy.  This is slower but hopefully more accurate, especially for short queries.
    logger.info('$$AUDIO = ' + self.transcript)
    if (self.transcript != ""):
      query = self.transcript
      self.transcripthistory.append(self.transcript)


    try:
      logger.info(f'$$QUERY={query}')
      synth.play_synth([50+12,52+12,48+12]) #
      #too slow..
      vars = {"**": self.transcriber.current_topic, "***": self.transcriber.current_book, "QUERY": query}
      vars["_"] = self.name
      self.transcriber.write(self.name, "Ask", vars, save=True) #save for book..
      self.func = "ask"
      if (self.qr_queue is not None):
        self.set_qr(self.func, vars) #answer quickly before loading graph..
        qr = "<<" + self.name + ">>\n"
        qr += self.qr + "\n"
        self.qr_queue.put(qr)
        self.qr = ""


      #for now just pause reader
    except Exception as e:
      logger.error(f'!!ask\n{e}')
      answer = "Sorry, I could not process your question."
      self.speak(answer)
      return -1

    return 0

  def get_book_context(self, book, num=5):
    #get context for book from book transcripts.  
    ret = f"**{book}\n"
    logger.info(f'Getting context for book {book}')

    if (book in self.transcriber.langmap):
      bookcmds = []
      bookdata = self.transcriber.langmap[book]
      if ('&&' in bookdata and bookdata['&&'] is not None and bookdata['('] != bookdata[')']):
        bookcmds = bookdata['&&'][bookdata['(']:bookdata[')']+1]
      bookcmds.sort(key=lambda x: abs(self.transcriber.timewindow.currenttime - x['timestamp']), reverse=True) #sort by recency to current time, most recent first.
      #use transcriber timewindow..
      logger.info(f'Found {len(bookcmds)} commands for book {book} during time window {self.transcriber.timewindow.currenttime} +/- {self.transcriber.timewindow.window }')
      sortedcmds = bookcmds[:num]
      sortedcmds.sort(key=lambda x: x['timestamp']) #sort by time for display.
      
      for cmd in sortedcmds:
        ret += f'$${datetime.fromtimestamp(cmd["timestamp"]).strftime("%Y%m%d_%H%M%S")}\n'
        ret += '\n'.join(cmd['lines']) + "\n"
    return ret

  def get_context(self, topic, time=-1, num=5):

    #get context for topic from book transcripts.  
    if (time == -1): #current window
      time = self.transcriber.timewindow.currenttime
    elif (time == -2): #prev window
      time = self.transcriber.timewindow.currenttime - self.transcriber.timewindow.window
    elif (time == -3): #next window
      time = self.transcriber.timewindow.currenttime + self.transcriber.timewindow.window
    elif (time < -3): #specific time
      time = self.transcriber.timewindow.currenttime + time

    ret = f"**{topic}\n"
#    if topic in self.alltopics:
#      topiccmds = self.alltopics[topic]
    if (topic in self.transcriber.langmap[self.name]['topics']):
      topicdata = self.transcriber.langmap[self.name]['topics'][topic]
      if 'data' in topicdata:
        topiccmds = topicdata['data']
      topiccmds.sort(key=lambda x: abs(time - x['timestamp']), reverse=True) #sort by recency to current time, most recent first.
      sortedcmds = topiccmds[:num]
      sortedcmds.sort(key=lambda x: x['timestamp']) #sort by time for display.
      context = []
      for cmd in sortedcmds:
        ret += f'$${datetime.fromtimestamp(cmd["timestamp"]).strftime("%Y%m%d_%H%M%S")}\n'
        ret += '\n'.join(cmd['lines']) + "\n"
    return sortedcmds, ret

  def select_topic_(self, sequence=[]):

    logger.info(f'> Select Topic_ {sequence}')
    print("> Select Topic_")
    newidx = self.selectedtopicindex
    if (len(sequence) > 0):
      if (sequence[-1] == self.keybot): #dont adjust if keybot, 
        return 1
      newidx = self.adjust_topic_index(self.mid-sequence[-1])
    logger.info(f'--{self.topicarray[newidx]}')
    self.func = "Select Topic_"
    #should make this more general.. send last ten links
    last15 = self.topicarray[max(0, self.selectedtopicindex-11):min(self.selectedtopicindex+13, len(self.topicarray))]
    last15.reverse() #reverse to match with Future:Past order in display.. [48 - 68]
    #does this match up with keys?  
    vars = {}
    vars['topic'] = self.topicarray[newidx]
    cmds, ctxt = self.get_context(self.topicarray[newidx], -1, 5) #get context for topic
    vars['context'] = ctxt.replace('\n', '<br>')

    start = 0
#    if self.selectedtopicindex < 12:
#      start = 12 - self.selectedtopicindex
    for i, l in enumerate(last15):
      i = i + start
      vars[f'{i}'] = l
#          vars[f'href{i}'] = l['href']
    vars['idx'] = newidx
    self.set_qr(self.func, vars)

#    self.speak(f'{vars["topic"]}')
    
    return 1
    #scroll up or back?  
    #list most likely topics based on recency and relevance to current topic.

  def select_topic(self, sequence=[]):
    selected = 0
    if (len(sequence) > 0):
      selected = self.mid - sequence[-1]

    self.selectedtopicindex = self.adjust_topic_index(selected)
    self.selectedtopic = self.topicarray[self.selectedtopicindex] if self.selectedtopicindex < len(self.topicarray) else None
    if (len(self.topichistory) < 1 or self.selectedtopic != self.topichistory[-1]):
      self.topichistory.insert(0, self.selectedtopic)

    cmds, ctxt = self.get_context(self.topicarray[self.selectedtopicindex], -1, 5) #get context for topic
    logger.info(f'> Select Topic {sequence}')
    #get bookmark at index selected
    self.func = "Select Topic"
    self.set_qr(self.func, {'context': ctxt.replace('\n', '<br>'), 'topic': self.selectedtopic})
#    logger.info(ctxt.replace('\n', '<br>'))
    #keep track of topic history..
    writtentopic = self.transcriber.write_topic(self.name, self.selectedtopic) #write topic to _meta.. to pick up in other tools.  
    self.transcriber.write_topic(self.name, self.selectedtopic, ctxt) #write topic context?  Get latest info for robot.. trigger read of this file..
    self.speak(f'{self.selectedtopic}')
    self.transcript = writtentopic #set transcript here to include into midi.  Dont include context for now too much repetition..
    return 0


  def select_book_(self, sequence=[]):

    logger.info(f'> Select Book_ {sequence}')
    print("> Select Book_")

    newidx = self.selectedbookindex
    if (len(sequence) > 0):
      if (sequence[-1] == self.keybot): #dont adjust if keybot, 
        return 1
      newidx = self.adjust_book_index(self.mid-sequence[-1])
    logger.info(f'--{self.bookarray[newidx]["**"]}')
    self.func = "Select Book_"
    #should make this more general.. send last ten links
    last15 = self.bookarray[max(0, self.selectedbookindex-11):min(self.selectedbookindex+13, len(self.bookarray))]
    last15.reverse() #reverse to match with Future:Past order in display.. [48 - 68]
    #does this match up with keys?  
    vars = {}
    vars['book'] = self.bookarray[newidx]['**']
    ctxt = self.get_book_context(self.bookarray[newidx]['**'], 5) #get context for book
    vars['context'] = ctxt.replace('\n', '<br>')

    start = 0
    if len(self.bookarray) - self.selectedbookindex < 12:
      start = 12 - (len(self.bookarray) - self.selectedbookindex)
#      start = 12 - len(self.bookarray) + self.selectedbookindex + 1
    vars['idx'] = self.selectedbookindex
    vars[':'] = self.selectedbookindex
    for i, l in enumerate(last15):
      i = i + start
      vars[f'{i}'] = l
#          vars[f'href{i}'] = l['href']
    vars['idx'] = newidx
    self.set_qr(self.func, vars)

#    self.speak(f'{vars["topic"]}')
    
    return 1
    #scroll up or back?  
    #list most likely topics based on recency and relevance to current topic.

  def select_book(self, sequence=[]):
    selected = 0
    if (len(sequence) > 0):
      selected = self.mid - sequence[-1]

    self.selectedbookindex = self.adjust_book_index(selected)
    self.selectedbook = self.bookarray[self.selectedbookindex] if self.selectedbookindex < len(self.bookarray) else None
    #set transcriber selected book for further writing..
    self.transcriber.current_book = self.selectedbook['**'] if self.selectedbook is not None else self.transcriber.current_book
    if (len(self.bookhistory) < 1 or self.selectedbook != self.bookhistory[-1]):
      self.bookhistory.insert(0, self.selectedbook)

    ctxt = self.get_book_context(self.bookarray[self.selectedbookindex]['**'], 5) #get context for book
    logger.info(f'> Select Book {sequence}')
    #get bookmark at index selected
    self.func = "Select Book"
    self.set_qr(self.func, {'context': ctxt.replace('\n', '<br>'), 'book': self.selectedbook['**']})
#    logger.info(ctxt.replace('\n', '<br>'))
    #keep track of topic history..
    writtentopic = self.transcriber.write_topic(self.name, self.selectedbook['**']) #write topic to _meta.. to pick up in other tools.  
    self.transcriber.write_topic(self.name, self.selectedbook['**'], ctxt) #write temp topic context?  Get latest info for robot.. trigger read of this file..
    self.speak(f'{self.selectedbook["**"]}')
    self.transcript = writtentopic #set transcript here to include into midi.  Dont include context for now too much repetition..
    return 0

  def show_book(self, sequence=[]):
    #just bring vscode to foreground for now..
    logger.info(f'> Show Book {sequence}')

    if (sequence[-1] == _META):
      #reset time..
      st = datetime.fromtimestamp(self.transcriber.timewindow.getStartTime())
      et = datetime.fromtimestamp(self.transcriber.timewindow.getEndTime())
      self.load_ext_links(st, et)

    vars = {}
    if self.selectedbook is not None:
      self.speak(f'{self.selectedbook["**"]}')
      vars['book'] = self.selectedbook['**']
      vars['context'] = self.get_book_context(self.selectedbook['**'], 5).replace('\n', '<br>')
    self.func = "Show Book"
    self.set_qr(self.func, vars)
    return 0
  
  def comment_(self, sequence=[]):
    if (len(sequence) == 1):

      logger.info(f'> Comment_ {sequence}')

      print("> Comment_ called")
      #get audio input for query.  
      duration = sequence[0]-self.keybot #in seconds
      duration *=3  #double duration for feedback
      from extensions.trey.speech import listen_audio
      self.now = datetime.now()
      self.feedbacknowstr = self.now.strftime("%Y%m%d_%H%M%S") #set nowstr for feedback.  

      at = listen_audio(duration, "comment.wav")
      #at.join() #wait for it to finish.
      #have to just use some keys until this is done.  
      #need to return 1 to indicate we need more keys.
      #but this is only called once.  

      return 0 #handled, this function will not be called again with further parameters.
    else:
      #get real-time input
      from extensions.trey.speech import transcribe_now
      self.func = "Comment_"
      self.transcript += transcribe_now() + "\n"
      self.set_qr(self.func, {'transcript': self.transcript})
      #update display.  
    return 1


  def comment(self, sequence=[]):
    logger.info(f'> Comment {sequence}')
    duration = sequence[0]-self.keybot if (len(sequence) > 0) else 5
    duration *=3  #triple duration for feedback
    print(f'> Comment for {duration} seconds')
    from extensions.trey.speech import transcribe_audio, get_duration, transcribe_audio_whisper, transcript_info
    timer = datetime.now()
#    self.transcript = transcribe_audio("feedback.wav")
    self.transcript = transcribe_audio_whisper("comment.wav") #try whisper for better accuracy.  This is slower but hopefully more accurate, especially for short feedback.


    dur = get_duration("comment.wav") #actual dynamic duration..
    if (dur == 0):
      duration = (timer - self.now).total_seconds() if self.now is not None else duration
    else:
      duration = dur

    lag = (datetime.now() - timer).total_seconds()
    lag = int(lag)
    print(f'Transcription completed in {lag} seconds: {self.transcript}')
    #get current line and previous line in case we are on a partial..
    #then find the most likely location from text.  
    #if we are reading a page, get current line of that page..

    if (len(self.transcript) > 0):
      self.transcripthistory.append(self.transcript)
      try:
        vars = {}
        vars['DURATION'] = duration
        vars['TRANSCRIPT'] = self.transcript
        vars['LANG'] = transcript_info['language'] if transcript_info is not None and 'language' in transcript_info else "unknown"
        fname = '../transcripts/' + self.name + '/' + self.feedbacknowstr + '.wav'
        vars['FILE'] = fname
        shutil.copy('comment.wav', fname) #keep a copy for training..
        self.transcriber.write(self.name, "Comment", vars)  
        self.set_qr("Comment", vars) #update QR with feedback data for debugging and record keeping.

      except Exception as e:
        print(f'Error writing feedback file: {e}')
    return 0
    


  #no good way to set book currently, too hard for audio input..  
  def set_book(self, sequence=[]):
    logger.info(f'> Set Book {sequence}')
    book = "Australian Open 2026"
    from extensions.trey.speech import transcribe_audio, transcribe_audio_whisper
    self.transcript = transcribe_audio_whisper("book.wav")

    logger.info('$$AUDIO = ' + self.transcript)
    if (self.transcript != ""):
      book = self.transcript
    from extensions.trey.trey import speak
    speak(f'Setting book: {book}')

    return 0


  def _set_book(self, sequence=[]):  
    logger.info(f'> _Set Book {sequence}')
    print("> _Set Book called")
    #get audio input for query.  
    from extensions.trey.speech import listen_audio
    at = listen_audio(5, "book.wav")
    #but this is only called once.  
    return 1


  def help(self, sequence=[]):
    """Show all commands."""
    logger.info(f'> Help {sequence}')
    return 0



  def pause(self, sequence=[]):
    """Pause Check."""
    logger.info(f'> Pause {sequence}')
    cacheno = -1
    if (len(sequence) > 0):
      cacheno = sequence[-1]-self.keybot #first key cache selection

    if (cacheno < 0):
      cacheno = self.lastcacheno
    else:
      cacheno = 100 + cacheno
    
    existing_book = self.bookmarks.get(self.transcriber.current_book, None)
    ctxt = self.get_book_context(self.transcriber.current_book, 5) #get context for book
    book_links = self.get_book_links(ctxt)
    if (existing_book is None):
      existing_book = {'total_read': 0, 'links': book_links, 'cacheno': cacheno, 'context': ctxt, 'q2': None}
    else:
      q2 = existing_book['q2']
      cacheno = existing_book['cacheno']
      total_read = existing_book['total_read']
      if (q2 is not None):
        while (q2 is not None and not q2.empty()):
            total_read = q2.get() #get current link number.  
      existing_book['total_read'] = total_read

    #pause trey.  
    self.set_qr("Pause", {'type': 'book', 'cacheno': cacheno})
    return 0

  def unpause(self, sequence=[]):  
    """Unpause Check."""
    logger.info(f'> Unpause {sequence}')
    cacheno = -1
    if (len(sequence) > 0):
      cacheno = sequence[-1]-self.keybot #first key cache selection

    if (cacheno < 0):
      cacheno = self.lastcacheno
      self.lastcacheno += 1
      if (self.lastcacheno > 120):
        self.lastcacheno = 100 #overwrite..
    else:
      cacheno = 100 + cacheno

    self.set_qr("Unpause", {'type': 'book', 'cacheno': cacheno})
    #get book context and read..
    existing_book = self.bookmarks.get(self.transcriber.current_book, None)
    ctxt = self.get_book_context(self.transcriber.current_book, 5) #get context for book
    book_links = self.get_book_links(ctxt)
    if (existing_book is None):
      existing_book = {'total_read': 0, 'links': book_links, 'cacheno': cacheno, 'context': ctxt, 'q2': None}
      self.bookmarks[self.transcriber.current_book] = existing_book
    elif (existing_book['context'] != ctxt):
        existing_book['links'] = book_links
        existing_book['context'] = ctxt
        existing_book['total_read'] = 0 #set back to 0 if context has changed, otherwise keep track of how much we have read for this book.
        #existing_book['cacheno'] = cacheno

    #dont overwrite cacheno if we already have one for this book, otherwise we lose track of it and cant pause again.
    q2, q3, stop_event = self.speak(ctxt, book_links, [], total_read=existing_book['total_read'], cacheno=existing_book['cacheno'])
    existing_book['q2'] = q2


    
    return 0


  def get_book_links(self, ctxt):
    """
    {
            href: link.href,
            text: link.innerText,
            bbox: {
                x: rect.x,
                y: rect.y,
                width: rect.width,
                height: rect.height
            },
            index: index
        }
    """
    book_links = []
    lines = ctxt.split('\n')
    cmds = self.transcriber.read_lines(self.transcriber.current_book, lines)
    total_read = 0
    for cmd in cmds:
      if cmd['type'] == '**':
        bytes_read = 0
        print(f'{cmd}')
        book_links.append({'href': cmd['lines'][0], 'text': cmd['topic'], 'bbox': self.bbox, 'index': total_read})
        for line in cmd['lines']:
          bytes_read = len(line) +1 #+1 for newline
        total_read += bytes_read

#    self.book_links = book_links #this is different usage..
    return book_links

  

  def ar2str(self, arr):
    """Array to String."""
    string_elements = [str(x) for x in arr]
    single_string = ", ".join(string_elements)

    return single_string

  def qr_in(self, cmds):
    #handle incoming QR data for now just MPE aftertouch. 
    #used for internal comms as well.. should change queue for that..
    for c in cmds:
      if (c['type'] == '#'):
        logger.info(f'Handling link command: {c}')
        try:
            playwrighty.open_link(c['cmd'])
        except Exception as e:
            logger.error(f"Error opening link: {e}")

        #handled
        return 0

    return 1



  def set_qr(self, func, param={}):
    """Set QR."""
    self.qr = "> " + func + "\n"
    for k,v in param.items():
        self.qr += f"$${k}={v}\n"
    self.qr += "$$\n"
    return 0  
  

  def speak(self, text, links=[], alt_text_data=[], total_read=0, lang="en", cacheno=-1):
    from extensions.trey.trey import speak
#    print(f'Speaking: {text}')
    #really want to be able to turn on/off speaking with some setting similar to OPACITY..

    return speak(text, links, alt_text_data, total_read, lang, cacheno)

  
  def generate(self, sequence=[]):
    logger.info(f'> Generate {sequence}')
    #write to transcript for vscode to handle book generation..
    self.func = "Generate"
    vars = {"**": self.transcriber.current_topic, "***": self.transcriber.current_book}
    vars["_"] = self.name

    self.transcriber.write(self.name, self.func, vars)  

    return 0

  def regenerate(self, sequence=[]):
    logger.info(f'> Regenerate {sequence}')
    #comment on what was generated, handle in vscode..
    self.func = "Regenerate"
    vars = {"**": self.transcriber.current_topic, "***": self.transcriber.current_book}
    vars["_"] = self.name

    self.transcriber.write(self.name, self.func, vars)  
    return 0

  def accept(self, sequence=[]):
    logger.info(f'> Accept {sequence}')
    self.func = "Accept"
    vars = {"**": self.transcriber.current_topic, "***": self.transcriber.current_book}
    vars["_"] = self.name

    self.transcriber.write(self.name, self.func, vars)  
    #just save in place..
    return 0

  def reject(self, sequence=[]):
    logger.info(f'> Reject {sequence}')
    self.func = "Reject"
    vars = {"**": self.transcriber.current_topic, "***": self.transcriber.current_book}
    vars["_"] = self.name

    self.transcriber.write(self.name, self.func, vars)  
    #return to original comment..
    return 0