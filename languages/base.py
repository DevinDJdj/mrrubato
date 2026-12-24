import hashlib
import logging
import os
import shutil
from pynput import *
import pytesseract
from PIL import Image
from io import BytesIO
import win32con
import time
import random
from datetime import datetime, timedelta

import languages.helpers.transcriber as transcriber
import extensions.trey.playwrighty as playwrighty

import mido
from mido import Message, MidiFile, MidiTrack, MetaMessage


logger = logging.getLogger(__name__)

class base:
  #define action for some sequences.  
  def __init__(self, config, qapp=None, startx=0):

    self.config = config
    self.transcriber = None
    self.qapp = qapp
    self.func = None
    self.mykeys = None
    self.cmd = None
    self.qr = "" #info for QR message
    self.qr_queue = None
    self.now = datetime.now()
    self.commentnowstr = self.now.strftime("%Y%m%d_%H%M%S") #set nowstr for feedback.  
    self.feedbacknowstr = self.now.strftime("%Y%m%d_%H%M%S") #set nowstr for feedback.
    self.feedback = []
    self.feedbackfile = ""
    self.startx = startx
    self.name = "base"
    #self.keybot = 49 #no keybot for dynamic and short/created languages...
    self.mid = 60 #middle C for bbox calc
    self.keybot = 61
    self.keyoffset = 0 #offset within octave
    self.octaveshift = 1 #number of octaves to shift up for dynamic keys
    self.maxseq = 10 #includes parameters
    self.callback = None
    self.transcript = ""
    self.funcdict = {}
    self.suggestions = []
    self.words = []

  def word(self, sequence=[]):
    """Word lookup."""
    
    cmd = ""
    sl = str(len(sequence))
    if (sl in self.config['languages'][self.name]):
      logger.info(f'Looking up sequence {sequence} in base')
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
    if hasattr(self, 'load_data'):
      self.load_data()
    else:
      logger.info(f'!! <{self.__class__.__name__}> No Data')
      print(f'!! <{self.__class__.__name__}> No Data')  
    return 0


  
  def load_data(self):

    #load language specific data into the config.  
    default = {
       "1":
        {
          "Error": [64],
          "OK": [66],
          "Good": [67],
        },
       "2":
        {
          "Pause": [61,60],
          "Unpause": [61,62],
          "Screen Toggle": [61,63],
          "Screenshot": [61,64],
        },
        "3":
        {
          "Comment": [61,65,66],
          #use 61,66
          "Help": [61,73,62],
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
        "Error": "error",
        "OK": "ok",
        "Good": "good",
        "Pause": "pause",
        "Unpause": "unpause",
        "Screen Toggle": "screen_toggle",
        "Screenshot": "screenshot",
        "Comment": "comment",
        "Help": "help",

    }
    self.helpdict = {
      "Error": {
"> ": "error", 
"$$": "", 
"&&": "Error,Dislike,Negative,Past",},
      "OK": {
"> ": "ok", 
"$$": "", 
"&&": "OK,Like,Positive,Present"},
      "Good": {
"> ": "good", 
"$$": "", 
"&&": "Good,Like,Positive,Present"},
      "Pause": {
"> ": "pause", 
"$$": "", 
"&&": "Pause"},
      "Unpause": {
"> ": "unpause", 
"$$": "", 
"&&": "Unpause"},

      "Screen Toggle": {
"> ": "screen_toggle", 
"$$": "$opacity | $record",
"&&": "Screen Toggle (Overlay),Record"},
      "Screenshot": {
"> ": "screenshot", 
"$$": "$bbox4",
"&&": "Take screenshot with optional bbox."},

      "Comment": {
"> ": "0=$DUR=5 seconds\n1=$DUR*3 seconds", 
"$$": "$DUR (audio duration), &comment", 
"&&": "Add comment to current book."},
            "Help": {
"> ": "help", 
"$$": "", 
"&&": "Show video commands."}, 

    }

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

    #seq will always be 0 in base language, only words.
    logger.info("-> "+ cmd + " " + str(sequence))
    if cmd in self.funcdict:
      logger.info("--> "+ cmd + " " + str(sequence))
      func = self.funcdict[cmd]
      #all require keybot at end.

      #this function called every time a key is pressed.

      if hasattr(self, func):
        #if 1 key.. no keybot
        if (cmd in self.config['languages'][self.name]["1"]):
          return getattr(self, func)(sequence)
        elif (len(sequence) == 1 and sequence[-1] == self.keybot):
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
  

  def qr_in(self, cmds):
    for c in cmds:
      if (c['type'] == '> ' and c['cmd'] == 'GIT FUNCTION_'):
        logger.info(f'Handling GIT FUNCTION_ command: {c}')
        # Implement the handling logic for GIT FUNCTIONS_ here.
        return 1

  def comment_(self, sequence=[]):
    if (len(sequence) == 1):

      logger.info(f'> Comment_ {sequence}')

      print("> Comment_ called")
      #get audio input for query.  
      duration = sequence[0]-self.keybot #in seconds
      duration *=3  #double duration for feedback
      from extensions.trey.speech import listen_audio
      self.now = datetime.now()
      self.commentnowstr = self.now.strftime("%Y%m%d%H%M%S") #set nowstr for feedback.  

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
    #start recording on 0, but return 1

    from extensions.trey.speech import transcribe_audio, get_duration, transcribe_audio_whisper
    timer = datetime.now()
#    self.transcript = transcribe_audio("feedback.wav")
#    self.transcript = transcribe_audio_whisper("comment.wav") #try whisper for better accuracy.  This is slower but hopefully more accurate, especially for short feedback.

    from extensions.trey.speech import transcribe_audio, listen_audio, get_duration, transcribe_audio_whisper

    logger.info(f'> Comment {sequence}')
    #stop recording.  for now just using fixed 10 seconds.  
    #needs to be async to do this properly.
    timer = datetime.now()

    self.transcript = transcribe_audio_whisper("comment.wav")
    dur = get_duration("comment.wav") #actual dynamic duration..
    if (dur == 0):
      duration = (timer - self.now).total_seconds() if self.now is not None else duration
    else:
      duration = dur

    lag = (datetime.now() - timer).total_seconds()
    lag = int(lag)
    print(f'Transcription completed in {lag} seconds: {self.transcript}')

    try:
      extra = f'$${self.commentnowstr}\n#'
      if (playwrighty.mybrowser is not None):
        total_read = playwrighty.update_page_offset()
        url = playwrighty.get_url()
        alias = playwrighty.get_alias(url)
        if (alias != ""):
          extra += f'{alias}|'
          vars['ALIAS'] = alias
        extra += f'{url}:{total_read}\n{self.transcript}'
        vars['URL'] = url
        vars[')'] = total_read
        original = playwrighty.get_text(-1, total_read) #default to about 60 chars..
        vars['&&'] = original
      vars['DURATION'] = duration
      vars['COMMENT'] = self.transcript
      vars['LAG'] = lag
      fname = '../transcripts/' + self.name + '/' + self.commentnowstr + '.wav'
      vars['FILE'] = fname
      shutil.copy('comment.wav', fname) #keep a copy for training..
      self.transcriber.write(self.name, "Comment", vars)  
      logger.info(f'> Comment& {vars}')
      #do we need offset here?  

      if (self.lasturl == url and random.random() < 0.9):              
        extra = f'$${self.commentnowstr}\n#:{total_read}\n{self.transcript}'
      self.transcriber.write_topic(self.name, "", extra, saveTranscript=False, saveBook=True)
      self.lasturl = url


    except Exception as e:
      print(f'Error writing comment file: {e}')

    return 0
    


  def help(self, sequence=[]):
    """Show all commands."""
    logger.info(f'> Help {sequence}')
    return 0

  def pause(self, sequence=[]):
    """Pause Video."""
    logger.info(f'> Pause {sequence}')
    self.set_qr("Pause", {'type': 'base'})
    self.stop_feedback()
    return 0

  def unpause(self, sequence=[]):  
    """Unpause Video."""
    logger.info(f'> Unpause {sequence}')
    self.set_qr("Unpause", {'type': 'base'})
    return 0


  def set_qr(self, func, param={}):
    """Set QR."""
    self.qr = "> " + func + "\n"
    for k,v in param.items():
        self.qr += f"$${k}={v}\n"
    self.qr += "$$\n"
    return 0  
  

  def screenshot_(self, sequence=[]):
    """Take Screenshot (internal)."""
    return self.mykeys.languages['video'].screenshot_(sequence)

  def screenshot(self, sequence=[]):
    """Take Screenshot."""
    #call video module to take screenshot
    return self.mykeys.languages['video'].screenshot(sequence)


  def read_feedback(self, folder=""):
    """Read Feedback."""
    logger.info(f'> Read Feedback {folder}')
    #for now assume midi file in folder, just take most recent one.  
    files = [f for f in os.listdir(folder) if f.endswith('.mid')]
    if (files):
      files.sort(reverse=True)
      feedbackfile = folder + '/' + files[0]
      mid = MidiFile(feedbackfile)
      lasttick = 0
      lengthmultiplier = len(self.feedback)/mid.length if mid.length > 0 else 1
      logger.info(f'Load Feedback file {feedbackfile} length {mid.length} multiplier {lengthmultiplier}')

      mytime = 0
      for i, track in enumerate(mid.tracks):
        for msg in track:
          if msg.type == 'note_on':
            note = msg.note
            offset = mytime*lengthmultiplier // 1000 #convert to seconds, assuming 1000 ticks per second for easy calculation
            #assuming relative offset stays same, not sure how to manage this meaningfully any other way for now
            self.feedback[offset].append({'_': note, '..': mytime*lengthmultiplier})
          mytime += msg.time

      if (len(self.feedback) > 0):
        logger.info(f'Loaded feedback with {len(self.feedback)} entries.')
        self.set_qr("Read Feedback", {'type': 'base', 'FEEDBACK': self.feedback, 'LENGTH': mid.length})
        qr = f"<<{self.name}>>\n"
        qr += self.qr + "\n"
        self.qr_queue.put(qr)
        self.qr = ""

    return 0
  
  def write_feedback(self):
    """Write Feedback."""
    #write midi representation of feedback array..
    mid = MidiFile()
#    mid.ticks_per_beat = 1000000
#    mid.tempo = 60
    track = MidiTrack()
#    track.append(MetaMessage('set_tempo', tempo=100000, time=0))
    mid.tracks.append(track)
    # Add the track_name meta message first (time=0)
#    track.append(MetaMessage('track_name', name='Lead Synth', time=0))# Add the track_name meta message first (time=0)
    lasttick = 0
    for i in range(len(self.feedback)):
      if (len(self.feedback[i]) > 0):
        for f in self.feedback[i]:
          #add note on and note off for each feedback word.  
          #use offset as time, and use word as note.  
          #for now just use first char of word as note, but this is not ideal.  
          temptime = round(f['..']*1000) #use offset as time in milliseconds, but need to convert to ticks.  For now just use milliseconds as ticks.
          note = f['_']
          track.append(Message('note_on', note=note, velocity=64, time=temptime-lasttick))
          track.append(Message('note_off', note=note, velocity=64, time=1))
          lasttick = temptime+1

    mid.save(self.feedbackfile)
    logger.info(f'> Write Feedback {self.feedbackfile}')

    return 0
  
  def get_feedback_offset(self, url=""):
    """Get Feedback Offset."""
    logger.info(f'> Get Feedback Offset {url}')
    if (playwrighty.mybrowser is not None):
      return playwrighty.get_feedback_offset()
    
    return -1, -1

  def stop_feedback(self, url=""):
    """Stop Feedback."""
    if (url == "" and playwrighty.mybrowser is not None):
      url = playwrighty.get_url()
    logger.info(f'> Stop Feedback {url}')
    if (self.feedbackfile != ""):
      vars = {}
      vars['FNAME'] = self.feedbackfile
      vars['URL'] = url
      alias = playwrighty.get_alias(url)
      if (alias != ""):
        vars['ALIAS'] = alias
      vars[':'], vars['LENGTH'] = self.get_feedback_offset(url)
      self.transcriber.write(self.name, "Stop Feedback", vars)  
      self.write_feedback() #save midi representation of feedback array.      
      self.feedbackfile = ""
      self.feedback = []



    return 0
  
  def init_feedback(self, url, length):
    """Initialize Feedback."""
    logger.info(f'> Init Feedback {url} {length}')
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    #make folder for this url if it doesn't exist.
    folder = '../transcripts/' + self.name + '/feedback/' + digest
    self.feedback = [[] for _ in range(length+1)] #simple array by second..
    if (not os.path.exists(folder)):
      os.makedirs(folder)
    else:
      #load feedback that exists..
      self.read_feedback(folder)

    self.transcript = ""
    self.now = datetime.now()
    self.feedbacknowstr = self.now.strftime("%Y%m%d_%H%M%S") #set nowstr for feedback.
    self.feedbackfile = folder + '/' + self.feedbacknowstr + '.mid'
    return 0
  
  def start_feedback(self, url=""):
    """Start Feedback."""
    if (url == "" and playwrighty.mybrowser is not None):
      url = playwrighty.get_url()
    logger.info(f'> Start Feedback {url}')

    if (self.lasturl == url):
      offset, length = self.get_feedback_offset(url)
      return offset, length
    else:
      try:
        self.lasturl = url

        #one file per session, we would need to combine them later if we want..
        offset, length = self.get_feedback_offset(url)
        if (length > 0):
          self.init_feedback(url, length)
        alias = playwrighty.get_alias(url)
        self.set_qr("Start Feedback", {"url": url, "alias": alias, "fname": self.feedbackfile})
        return offset, length
      except:
        logger.error(f'Error starting feedback for {url}')
        self.lasturl = ""
        self.transcript = ""
    return -1, -1     

  def update_feedback(self, offset, word):
    """Update Feedback."""
    logger.info(f'> Update Feedback {offset} {word}')
    if (offset > 0 and offset < len(self.feedback)):
      self.feedback[int(offset)].append({'_': word, '..': offset})
      self.set_qr("Update Feedback", {"FEEDBACK": [{"_": word, "..": offset}]  })
    return 0  
  
  def error(self, sequence=[]):
    """Indicate Error."""
    logger.info(f'> Error {sequence}')
    offset, length = self.start_feedback()
    self.update_feedback(offset, sequence[-1])

    return 0
  
  def ok(self, sequence=[]):
    """Indicate OK."""
    logger.info(f'> OK {sequence}')
    offset, length = self.start_feedback()
#    self.set_qr("OK", {"time": datetime.now().isoformat()})
    self.update_feedback(offset, sequence[-1])
    return 0
  
  def good(self, sequence=[]):
    """Indicate Good."""
    logger.info(f'> Good {sequence}')
    offset, length = self.start_feedback()
    self.update_feedback(offset, sequence[-1])
    return 0
   

  def screen_toggle(self, sequence=[]):
    """Toggle Screen Overlay."""
    #call video module to toggle screen overlay
    return 0
  

  def speak(self, text, links=[]):
    from extensions.trey.trey import speak
#    print(f'Speaking: {text}')
    return speak(text, links)

  
