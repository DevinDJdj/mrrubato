import * as vscode from 'vscode';
import path, { posix, basename } from 'path';
import * as tokenizer from './tokenizer'; // Import the Token interface
import * as  Worker from './worker'; // Import the Worker class

//import { LANG } from './languages/base';
import { setArrayEntry, setFunctions, getFunctions } from './midi/state';

//export var currentfunctions = [];
import { LocalIndex } from 'vectra';
import * as FlexSearch from 'flexsearch';
import fuzzysort from 'fuzzysort';
import { Ollama } from 'ollama';
import * as fs from 'fs';
import { get } from 'http';
/*
    * Book.ts - This file is part of the GitBook extension for VSCode.
    * It manages the GitBook structure, repositories, and content retrieval.
    * this will be the book used for autocompletion logic and genbook will be used 
    * when creating entries.  
    * This way we keep separate the guidance of this thought and the generated thought.  
    * Not sure if this will chain properly, but at least one-step thought will work I think.  
*/

//**/web/public/git.js pulled originally from here.  
//only need some of this.  
const oll = new Ollama({
  host: 'http://localhost:11434',
});

var gitbook = [];
var gitcommits = [];
var selectedgitindex = 0; //which repo are we using?  

var gitstruct = {"bydate": {}, "bytopic": {}, "alltopics": "", "allcontent": {}}; //context holds sequential string.  
var gittoken = null;
var gitcurrentpath = "";
var gitcurrentfolder = "";
var gitcurrentcontents = "";
var gitcurrentbook = "";
var gitcurrentcontentstype = "javascript";
var gitcurrentscrollinfo = null;

export const GIT_BOOK = 0; //always get book.  Load from DB eventually.  
export const GIT_CODE = 1;
export const GIT_DETAILS = 2;
export const GIT_RELATIONS = 4;
export const GIT_DB = 8;

export const BOOK_OPEN_FILE = 1;
export const BOOK_OPEN_WEB = 2;
export const BOOK_OPEN_GIT = 4;

var opennature = BOOK_OPEN_FILE; //how do we open the book page?  File, web, git.

var gitnature = GIT_CODE | GIT_DETAILS; //do we retrieve history and commits?  

export var currenttopic = "NONE";
export var selectedtopic = "NONE";
var lastlogtopic = "NONE";

var currenttopicline = 0;
var currentrefline = 0;
var currentref = "NONE";

export var selectionhistory = {};
export var environmenthistory = [];
export var queryhistory = [];

//export var currentfunctions = [];

export var ollama_model = 'gemma4:e4b';
//ollama_model = 'gemma3:4b';

var mytime = new Date().getTime()/1000; //set the time in seconds


var myCodeMirror = null;
var tempcodewindow = null;
var usetempcodewindow = false;
var definitions = {"REF": "#", "REF2": "##", "TOPIC": "**", "STARTCOMMENT": "<!--", "ENDCOMMENT": "-->", "CMD": ">", "QUESTION": "@@", "NOTE": "--", "SUBTASK": "-"};
//have to include >, -> to get to -->
//have to include -, --, !-- to get to <!--


export function setModel(model: string) {
    ollama_model = model;
}



function fnEnv(lines : Array<Array<tokenizer.Token>>, currentindex: number)  {
    //this will be used to create a token for the environment variable.  
    //look at the tokens and take proper action.  
    if (currentindex === 0){
        //parse the command.  
        //if currentindex+1 is -
        //if currentindex+1 is +
        //if currentindex+1 is ID
        //if currentindex+1 is **
    }
    //return completion or error message if misformatted.  
    return "ENV ";
}
function fnTopic(lines : Array<Array<tokenizer.Token>>, currentindex: number)  {
    return "TOPIC ";
}

function fnWork(lines : Array<Array<tokenizer.Token>>, currentindex: number)  {
    //this will be used to create a token for the environment variable.  
    //look at the tokens and take proper action.  
    if (currentindex === 0){
        //parse the command.  
        //if currentindex+1 is -
        //if currentindex+1 is +
        //if currentindex+1 is ID
        //if currentindex+1 is **
    }
    //return completion or error message if misformatted.  
    return "WORK ";
}

export var defmap = [{"#": "REF",">": "CMD", "-": "SUBTASK", "@": "USER", ";": "COMMENT"}, 
    {"##": "REF2", "~~": "SUGGESTION", "**": "TOPIC", "@@": "QUESTION", "->": "DGRAPH", 
        "::": "SUMMARY", "&&": "CONTEXT", 
        "--": "NOTE", "==": "ANSWER", "$$": "ENV", "!!": "ERROR", "%%": "WORKER"}, 
    {"-->": "ENDCOMMENT", "!--": "ERRORNOTE" }, 
    {"<!--": "STARTCOMMENT"}];

export var fnmap = {"$$": fnEnv, "%%": fnWork, "**": fnTopic};
//do we want slash?  
export var defstring = "~!@#$%^&*<>/:;-+=";


export interface BookTopic {
    file: string;
    line: number;
    topic: string;
    "_": string; //this is the type of topic, based on the definition map.
    "**": string; //this is the full topic string, including the definition characters.
    "..": number; //this is the timestamp of the topic in milliseconds since epoch.
    ":": number, //this is the line number
    data: string;
    date: number; //date in YYYYMMDD format.
    sortorder: number;
    allfunctions?: vscode.DocumentSymbol[];
}

export interface BookData {
    topic: string;
    data: Record<string, Array<any>>; //json structure of string -> Array

}

export interface QueryEntry {
    query: string;
    expanded?: string;  
    response?: string;
}

export var vectrafixes: {[key: string] : boolean } = {};

export var alltopics: string[] = [];
export var alltopicdata: Array<BookTopic> = [];
export var alltopicsa: string[] = [];

export var envarray: {[key: string] : string} = {}; //environment variables.

export var topicarray: {[key: string] : Array<BookTopic> | undefined} = {};
export var topicdata: {[key: string] : BookData | undefined} = {};

var bookvectorFolder = "vecbook"; //this will be used to store the book vector folder.
//no sharding for now, but perhaps shard per time period.  
export var topicvectorarray: {[key: string] : LocalIndex | undefined} = {};

export var temptopics: string[] = [];
export var temptopicarray: {[key: string] : Array<BookTopic> | undefined} = {};

export var commandarray: {[key: string] : Array<BookTopic> | undefined} = {};

export var arrays: {[key: string] : {[key: string] : Array<BookTopic> | undefined}} = {};
//this will look like arrays[">"]["TOPIC"] = ...

/*
var FlexSearchParams = {
    encode: "balance",
    threshold: 0.6, // Adjust this value to control fuzzy matching sensitivity
    store: true
};
*/
var FlexSearchParams = {};
export var ftsindex : FlexSearch.Index = new FlexSearch.Index(FlexSearchParams);


var refarray = [];

let mynow = new Date(); //get the current date in YYYYMMDD format.    

let NEXT_TERM_ID = 1;

export let MAX_SELECTION_HISTORY = 10; //max number of topics to keep in history.

var bookgraph = {}; //store topic relationships.  

export var workspaceUri = vscode.workspace.workspaceFolders[0].uri;
let topicchanged = false;
//store data as tabs open and close and based on location in the tab.  
//from this info generate the context when querying the model.  
//right now only front-side loading.  Possibly add RAG processing later?  
//need to include some random data in the context to make sure 
//the logic is not circular.  

function getDigraph(topic, templist, depth=12){
    let str = "";
    if (!(topic in bookgraph)){
      bookgraph[topic] = {};
      bookgraph[topic][topic] = 1;
    }
    else{
      bookgraph[topic][topic] += 1; //self is just a counter.  Not for weight calculation.  
      if (topic === "web/public/page.html"){
        let j=0;
      }
    }
    for (let i=0; i<templist.length; i++){
      if (!(templist[i] in bookgraph[topic])){
        bookgraph[topic][templist[i]] = depth-i;
      }
      else{
        if (templist[i] !== topic){
          bookgraph[topic][templist[i]] += depth-i;
        }
      }
    }
  }
  
  function buildTopicGraph(start, end, depth=6){
    //create digraph structure.  
    //calculate weights and structure.  
    //array[topic][topic] = weight
    //bookgraph, gitgraph
    //load by date
    //bookgraph
    console.log(start);
    console.log(end);
    var dstart = parseInt(start);
    var dend = parseInt(end);
    let bookstr = "";
    bookgraph = {};
    let counter = 0;
    let templist = [];
    //not most efficient, but for now this will work.
    for (const [key, value] of Object.entries(topicarray)) {
        for (let j=0; j<value.length; j++){
            if (value[j].date >= dstart && value[j].date <= dend){
                templist.push(value[j].topic);
                if (templist.length > depth){
                    //create first and shift.  
                    let topic = templist.shift();
                    getDigraph(topic, templist);
                }
            }
        }
    }
  
    while (templist.length > 0){
      let topic = templist.shift();
      getDigraph(topic, templist);
    }
  
  
  }
  



export function logCommand(command: string, topic: string = "") {
    //log the command in genbook.  
    //add here to selection history..
    //parse all lines..

    try {
        const mySettings = vscode.workspace.getConfiguration('mrrubato');	
        let genbookFolder = mySettings.genbookfolder;
        const editor = vscode.window.activeTextEditor;
        if (editor) {
            const fullpath = editor.document.fileName;
            if (fullpath.startsWith(genbookFolder)) {
                //dont log commands in the genbook folder.
                return;
            }
        }

    
        let logPath = genbookFolder + "/" + formatDate(mynow) + ".txt"; //get the date in YYYYMMDD format.
        let topiccmd = "";
        if (topic !== "") {
            if (lastlogtopic !== topic) {
                //do something if the topic has changed
                topiccmd = `**${topic}\n`;
            }
            lastlogtopic = topic;
        }
        setTimeout(() => {
            updatePage(logPath, topiccmd + command, -1, -1, false);
        }, 3000); 
        //delay in case of commands such as this 
        //> git subtree add 
        addLogHistory(command); //add all autocompletion orders..


    }
    catch (error) {
        console.error(`Error reading file: ${error}`);
    }

}

export function getTokens(str: string): Array<Array<tokenizer.Token>> {
    return tokenizer.tokenize(str);

//    return [];
}
export function executeTokens(tokens: Array<Array<tokenizer.Token>>, topic: string = "NONE"): string {
    return tokenizer.execute(tokens, topic);
}

export function getCommandType(str: string) : [string, string] {
    if (str.length < 2){
        return ["", ""];
    }
    else{
        return [str.charAt(0), str.charAt(1)]; //get the first two characters of the string for now.
    }

}

export function open(context: vscode.ExtensionContext | null = null) {
    return getBook(context);


}

export function close() {
    //save the book if needed.
    
}

function getDateFromString(dateString: string): Date {
    if (dateString.length !== 8) {
        return new Date();  // Return current date if the string is not in the expected format
    }
    const year = parseInt(dateString.substring(0, 4), 10);
    const month = parseInt(dateString.substring(4, 6), 10) - 1; // Months are 0-indexed
    const day = parseInt(dateString.substring(6, 8), 10);
    return new Date(year, month, day);
}

function getDaysBetweenDates(startDate : Date, endDate: Date) : number{
    const startTime = startDate.getTime();
    const endTime = endDate.getTime();
    const timeDiff = endTime - startTime;
    const daysDiff = Math.round(timeDiff / (1000 * 60 * 60 * 24));
    return daysDiff;
}


export function setTime(t : number, w: number, s: number, e: number, open=true) {
    const date = new Date(t * 1000);
    sortRecency(date);
    let dstring = formatDate(date);
    //if this book exists?  
    if (dstring in topicarray){
        //get the topics for this date.
        if (open) {
            select(dstring);
            vscode.commands.executeCommand('workbench.action.chat.open', "@mr /read " + "**" + dstring );
        }

    }
    //for now just sort by this date.. 
    //eventually use the window as well perhaps for context creation..
}

function sortRecency(mydate: Date = new Date()) {
    sortArray(topicarray, '', mydate); //sort the topic array by date.
    for (let i=0; i<defmap.length; i++) {
        for (const [key, val] of Object.entries(defmap[i])) {
            sortArray(arrays[key], key, mydate);
        }
    }

}

function getRecency(bt : Array<BookTopic>, mydate: Date = new Date()) : number {
    let cumdate = 0;
    for (let i = 0; i < bt.length; i++) {
        //need better calculation of recency.
        let numdays = Math.abs(getDaysBetweenDates(getDateFromString(bt[i].date.toString()), mydate));
        cumdate += numdays;
        bt[i].sortorder = numdays;
    }
    if (bt.length > 0){
        return cumdate / bt.length; //average recency of the topics.
    }
    else{
        return 0;
    }
}


export function itemToDoc(item: BookTopic): string {
    const folderUri = workspaceUri;    

    let ret = "";
    let fname = item.file;
    fname = fname.replace(folderUri.path + "/", ""); //remove the folder path from the file name for display purposes.
    let fileUri = folderUri.with({ path: posix.join(folderUri.path, fname) });
    //need to rewrite dates to something else..

    ret += `Line: ${item.line}, Sort: ${item.sortorder}  \n`;
    ret += `**${item.topic}  \n`;
    ret += `Date: ${item.date}  \n`;

    ret += `Link: [${fname}](${fileUri}#L${item.line})  \n`;
    let data = item.data.substring(0, 255);
    ret += `Data: ${data}  \n`;

    return ret;
}

export function findTopicsCompletion(str: string = "") : string[]{
    let myarray = [];
    let sortText = "0000";
    const folderUri = workspaceUri;    
    if (str === ""){
        for (const [key, value] of Object.entries(topicarray)) {
            if (value !== undefined && value.length > 0) {
                let ci = new vscode.CompletionItem(key, vscode.CompletionItemKind.Text);
                ci.detail = `**${key}`;
                let doc = "";
                sortText = "0000";
                for (let item of value) {

                    let fname = item.file;
                    fname = fname.replace(folderUri.path + "/", ""); //remove the folder path from the file name for display purposes.
                    let fileUri = folderUri.with({ path: posix.join(folderUri.path, fname) });
                    //need to rewrite dates to something else..

                    doc += `Line: ${item.line}, Sort: ${value[0].sortorder}  \n`;
                    doc += `Link: [${fname}](${fileUri}#L${item.line})  \n`;
                    let data = item.data.substring(0, 255);
                    //add formatting here for timestamp and OCR if available.  
                    doc += `Data: ${data}  \n`;
                    //set sortText to top if it is in selection history.  
                    if (!selectionhistory['**']) {
                        selectionhistory['**'] = [];
                    }
                    const found = selectionhistory['**'].findIndex((t) => t === item.topic);
                    if (found > -1){
                        sortText = (MAX_SELECTION_HISTORY-found).toString(10).padStart(4, '0').toUpperCase();
                    }
                    
                }
                ci.documentation = new vscode.MarkdownString(`${doc}`);
                if (sortText === "0000"){
                    sortText = parseInt(value[0].sortorder.toString()).toString(10).padStart(4, '0').toUpperCase();
                }
                ci.sortText = sortText;
                myarray.push(ci);
            }                    
        }
        myarray.sort((a, b) => a.sortText.localeCompare(b.sortText));
        return myarray;
    }
    else{
        let firstchar = str.substring(2,3);
        let retarray = [];
        let linePrefixFull = str.substring(2);
        for (let i=0; i<alltopicsa.length; i++) {
            if (alltopicsa[i] === firstchar){
                //this is the first one.  
                for (let j=i; j<alltopics.length; j++) {
                    let key2 = alltopics[j];
                    if (key2.startsWith(linePrefixFull) && retarray.find((topic) => topic === key2) === undefined) {
                        retarray.push(key2);

                    }
                    else{
                        break; //stop looking.  We are sorted.
                    }
                }
            }

        }
        getTempTopicsFromPath(linePrefixFull);
        //add what we have found in the temp topic array.  
        for (let i=0; i<temptopics.length; i++) {

            //this needs relative path to work.  
            let key = temptopics[i];
            if (key.startsWith(linePrefixFull)) {
                retarray.push(key);
            }
        }
        adjustSort(retarray);

        for (let i=0; i<retarray.length; i++) {
            let key = retarray[i];
            if ((topicarray[key] !== undefined && topicarray[key].length > 0))  {
                let ci = new vscode.CompletionItem(key.substring(linePrefixFull.length), vscode.CompletionItemKind.Text);
                ci.detail = `**${key}`;
                let doc = "";
                for (let item of topicarray[key]) {
                    doc += itemToDoc(item);

                }
                ci.documentation = new vscode.MarkdownString(`${doc}`);
                ci.sortText = parseInt(topicarray[key][0].sortorder.toString()).toString(10).padStart(4, '0').toUpperCase();
                myarray.push(ci);
            }                    
            else{
                //temp topic.  
                let ci = new vscode.CompletionItem(key.substring(linePrefixFull.length), vscode.CompletionItemKind.Text);
                ci.detail = `**${key}`;
                //get file path.  
                let filename = getUri(key);
                let doc = "";
                doc += `File: ${key}, Line: 0, Sort: 0\n`;
                //dont specify line number.  Open where we were.  
                doc += `Link: [${key}](${filename.path})\n`; 

                ci.documentation = new vscode.MarkdownString(`${doc}`);
                //set to end of list.  
                let tempsort = 65535;
                ci.sortText = tempsort.toString(10).padStart(4, '0').toUpperCase();
                myarray.push(ci);

            }
        }

        return myarray;
    }

}
export function findInputTopics(inputString : string) : string[]{
    // Create a regex pattern to match double asterisks and capture the text after them
    //need to add newline at start.  
    const matches = [...inputString.matchAll(/\*\*/g)];
    let ret = [];
    console.log(`Input string: ${inputString}`);
    console.log(`Finding input topics in string: ${matches}`);
    for (const match of matches) {
        console.log(`Found topic input : ${match}`);
        if (match.index !== undefined && match.index >= 0) {
            let end = inputString.indexOf(' ', match.index);
            if (end === -1) {
                end = inputString.length; // If no space found, take the rest of the string
            }
            let key = inputString.substring(match.index + 2, end).trim();
            //deduplicate ret array.  Keep only first instance
            const index = ret.indexOf(key, 0);
            if (index > -1) {
            }
            else{
                ret.push(key);
                //dont use the "books/" prefix in the key for topics..
                //but for now we will just use both..
                if (key.startsWith("books/")){
                    
                    key = key.substring("books/".length);
                    ret.push(key);
                }
            }
        
        }
    }
    
    return ret;
}
  
export async function getTempTopicsFromPath(path: string) : Promise<Array<string>> {
    //get the file name from the path.  
    //this will be used to get the file name from the path.  

    try{
        let topics = await readFileNamesInFolder(path);
        //create new entries in the topicarray.
        //these should be relative paths now.  
        for (let i=0; i<topics.length; i++) {
            let mytopic = topics[i];
            const found = temptopics.find((topic) => topic === mytopic);
            if (!found) {
                temptopics.push(mytopic); //add the topic to the array.
            }
        }
        return topics;
    }
    catch (error) {
        console.error(`Error reading file: ${error}`);
        return [];
    }
}
export function adjustSort(array: Array<string>) {
    //go through topicarray
    //and adjust the sort order based on the date.
    //and other things.  

}

//do we want to reset all here?  
//for now the book isnt large enough to worry about this type of performance.  But...
function sortArray(array: {[key: string] : Array<BookTopic> | undefined}, typekey='', mydate: Date = new Date()) {
    if (typekey===''){
        alltopics = []; //reset all topics.
        alltopicsa = []; //reset all topics.
    }

    Object.keys(array).forEach((key) => {
        if (array[key] !== undefined) {
            //sort the topics by date.  
            if (array[key].length > 0) {
                array[key][0].sortorder = getRecency(array[key], mydate); //set the sort order to recency.
            }
        }
        alltopics.push(key);
        alltopicsa.push(key.substring(0,1)); //add the first character of the topic to the array.
    });

}

export function printENV(){
    for (let i=0; i<environmenthistory.length; i++) {
        console.log("$$" + environmenthistory[i] + " = " + envarray[environmenthistory[i]]);
    }

}

export function removeFromEnvironment(str: string) {
    //remove the topic from the environment.  
    const found = environmenthistory.findIndex((t) => t === str);
    if (found > -1){
        environmenthistory.splice(found, 1); //remove the topic from the selection history.
    }
    delete envarray[str]; //remove the value from the environment array.
}

export function addToEnvironment(str: string, value: string) {
    //add the topic to the environment.  
    const found = environmenthistory.findIndex((t) => t === str);
    if (found < 0){
        environmenthistory.push(str); //add the topic to the selection history.
    }
    else{
        environmenthistory.splice(found, 1); //remove the topic from the selection history.
        environmenthistory.push(str); //add the topic to the end of the selection history.
    }
    envarray[str] = value; //update the value in the environment array.
    if (environmenthistory.length > MAX_SELECTION_HISTORY*2) {
        environmenthistory.shift(); //remove the first element from the array.
    }        
}

export function removeFromHistory(topic: string, key="**"){
    const found = selectionhistory[key]?.findIndex((t) => t === topic) ?? -1;
    if (found > -1){
        selectionhistory[key].splice(found, 1); //remove the topic from the selection history.
    }

}

export function addQueryHistory(query: QueryEntry){
    //add the query to the history.
    const found = queryhistory.findIndex((t) => t.query === query.query);
    if (found < 0){
        queryhistory.push({'query': query.query, 'expanded': query.expanded, 'response': query.response}); //add the query to the history.
    }
    else{
        let obj = queryhistory[found];
        queryhistory.splice(found, 1); //remove the query from the history.
        if (query.expanded !== undefined) {
            obj.expanded = query.expanded; //update the expanded value.
        }
        if (query.response !== undefined) {
            obj.response = query.response; //update the response value.
        }
        if (query.query !== undefined) {
            obj.query = query.query; //update the query value.
        }
        queryhistory.push(obj); //add the query to the end of the history.
    }
}


function addLogHistory(cmd: string){
    let alllines = cmd.split("\n");
    if (alllines.length > 1){
        //multiple line command, run each line.  need sequential thread.  
        for (let line of alllines){
            //get each defstring..

            keyfind: for (let j=defmap.length-1; j>=0; j--) {
                for (const [k, v] of Object.entries(defmap[j])) {
                    //for now excluding the '-' key.
                    if (line.startsWith(k)) {
                        let t = line.substring(k.length);
                        const found = selectionhistory[k]?.findIndex((x) => x === t) ?? -1;
                        if (found > -1){
                            removeFromHistory(t, k); //dont keep duplicates in the selection history.
                        }
                        addToHistory(t, k);
                    }
                }
            }
        }
    }

}
export function addToHistory(topic: string, key="**"){
    //add the topic to the history.  
    if (!selectionhistory[key]) {
        selectionhistory[key] = [];
    }
    const found = selectionhistory[key].findIndex((t) => t === topic);
    if (found < 0){
        selectionhistory[key].push(topic); //add the topic to the selection history.
    }
    else{
        selectionhistory[key].splice(found, 1); //remove the topic from the selection history.
        selectionhistory[key].push(topic); //add the topic to the end of the selection history.
    }
    if (selectedtopic !== topic) {
        selectedtopic = topic; //set the selected topic to the current topic.
        topicchanged = true; //set the topic changed flag to true.
    }
    if (selectionhistory[key].length > MAX_SELECTION_HISTORY) {
        selectionhistory[key].shift(); //remove the first element from the array.
    }    
}

function getWebviewContent(topic: string): string {
    //get all book content with links to files in the digraph.  
    //use the digraph we have already built here.  

    return "Web Book for " + topic;    
}

function webBook(topic: string){
    //this will be used to get the web book for the topic.  
    //this will be used to get the web book for the topic.  
    //for now just return the topic.  
    //later we will get the web book from the server.  
      // Create and show panel
      /*
      const panel = vscode.window.createWebviewPanel(
        topic,
        topic,  // Title of the panel
        vscode.ViewColumn.One,
        {}
      );

      // And set its HTML content
      panel.webview.html = getWebviewContent(topic);
      */

      //for now just open externally.  
      const mySettings = vscode.workspace.getConfiguration('mrrubato');	

      //analyze the topic web external link.  
      vscode.env.openExternal(vscode.Uri.parse(mySettings.webbookurl + topic)); //open the web book in the browser.

}


export function getURLAndIndex(link: string): [string, number] {
    let total_read = 0;
    let ret = link;
    let pipe = ret.indexOf('|');
    if (pipe !== -1) {
        ret = ret.substring(pipe + 1);
    }
    let colon = ret.lastIndexOf(':');
    if (colon !== -1) {
        total_read = parseInt(ret.substring(colon + 1));
        ret = ret.substring(0, colon);
    }
    return [ret, total_read];
}

function getMyUris(topic: string, externalpath: string = "", folderPath: string = '') : vscode.Uri[] {
    //why keep both folderPath and externalpath?
    //how many to return..
    //check if file or folder
    let ret = [];
    let folderUri = folderPath ? vscode.Uri.file(folderPath) : workspaceUri;
    if (externalpath !== ""){
        const parentPath = path.dirname(folderUri.path);
        folderUri = folderUri.with({ path: parentPath });
        folderUri = folderUri.with({ path: posix.join(folderUri.path, externalpath) });
    }
    // this should be a book path.  Use as you would work on the project.  
    var uripath = topic;
    if (!Number.isNaN(Number(topic)) && topic.length===8) {
        uripath = topic + ".txt";
    }
    let fileUri = folderUri.with({ path: posix.join(folderUri.path, uripath) });
    if (fs.existsSync(fileUri.fsPath)) {
        if (fs.lstatSync(fileUri.fsPath).isDirectory()) {
            //this is a directory.  Get the index file for the directory.  
            //find latest file in directory..
            const files = fs.readdirSync(fileUri.fsPath);

            let latestFile = null;
            let latestMtime = 0;
            for (const file of files) {
                const filePath = posix.join(fileUri.fsPath, file);
                const stats = fs.statSync(filePath);
                if (stats.isFile() && stats.mtimeMs > latestMtime) {
                    latestMtime = stats.mtimeMs;
                    latestFile = file;
                }
                const tempUri = folderUri.with({ path: posix.join(folderUri.path, topic, file) });
                ret.push(tempUri);
            }
            ret.sort((a, b) => a.fsPath.localeCompare(b.fsPath)); //sort alphabetically?  Maybe ok..
//            if (latestFile) {
//                fileUri = folderUri.with({ path: posix.join(folderUri.path, topic, latestFile) });
//            }
        }
        else{
            const stats = fs.lstatSync(fileUri.fsPath);
            ret.push(fileUri);

        }
    }
    return ret;

}


async function getAllFunctionsInFile(uri: vscode.Uri) {
    // 1. Execute the built-in document symbol provider
    const symbols = await vscode.commands.executeCommand<vscode.DocumentSymbol[]>(
        'vscode.executeDocumentSymbolProvider',
        uri
    );

    if (!symbols) return [];

    // 2. Recursively filter out symbols that are functions or methods
    const functions: vscode.DocumentSymbol[] = [];
    
    function filterFunctions(symbolList: vscode.DocumentSymbol[], depth: number = 0, maxDepth: number = 3) {
        for (const symbol of symbolList) {
            if (
                symbol.kind === vscode.SymbolKind.Function || 
                symbol.kind === vscode.SymbolKind.Method
            ) {
                functions.push(symbol);
            }
            // Language servers often nest functions inside classes or scopes
            if (symbol.children && symbol.children.length > 0) {
                if (depth < maxDepth) {
                    filterFunctions(symbol.children, depth + 1, maxDepth);
                }
            }
        }
    }

    filterFunctions(symbols);
    functions.sort((a, b) => a.range.start < b.range.start ? 1 : -1);
    return functions;
}

function getExtension(filename: string): string | undefined {
  const dotIndex = filename.lastIndexOf('.');
  if (dotIndex !== -1 && dotIndex !== 0) {
    return filename.substring(dotIndex + 1);
  }
  return undefined;
}

//open date files
function opend(topic: string){

        //special handling for date files, create book entry on select..
        //open date file on select even if it doesnt exist..
        const folderUri = getBookUri();

        let fileUri = folderUri.with({ path: posix.join(folderUri.path, topic + ".txt") });
        console.log(`Creating date file for topic: ${topic} at path: ${fileUri.path}`);

        if (!fs.existsSync(fileUri.fsPath)) {
            //create the file if it doesn't exist.  
            try {
                fs.writeFileSync(fileUri.fsPath, "");
            } catch (err) {
                console.error(`Failed to create date file for topic: ${topic} at path: ${fileUri.fsPath}`, err);
            }
        }
        const genfolderUri = getGenBookUri();

        const genbookUri = genfolderUri.with({ path: posix.join(genfolderUri.path, topic + ".txt") });
        if (fs.existsSync(genbookUri.fsPath)) {
            console.log(`Found existing genbook file for topic: ${topic} at path: ${genbookUri.fsPath}`);
            vscode.workspace.openTextDocument(genbookUri).then(doc => {
                vscode.window.showTextDocument(doc, {preview: false});
            });
        }

}


//open all workspaces
function openw(topic: string, fname: string, open: number = opennature){
    for (const folder of vscode.workspace.workspaceFolders || []) {

        try{
            //read books for this topic
            let fileUris = getMyUris(fname, path.join(folder.uri.fsPath, 'books'));
            //started using this, but really dont want leading books/
            readBooksContent(fileUris, topic);
            //read this topic
            fileUris = getMyUris(fname, folder.uri.fsPath);
            readBooksContent(fileUris, topic);

            let fileUri = fileUris.length > 0 ? fileUris[fileUris.length - 1] : null; //start with last entry..
            if (fileUri) {
                console.log(`Opening matching topic entry: ${fileUri.path}`);
                vscode.workspace.openTextDocument(fileUri).then(doc => {
                    if (open & BOOK_OPEN_FILE && fileUri) {
                        console.log(`Showing text document for fileUri: ${fileUri.fsPath}`);
                        vscode.window.showTextDocument(doc, {preview: false}); //keep the document open in case of tab switch..
                    }
                });
                if (open & BOOK_OPEN_WEB) {
                    webBook(topic); //open the web view for the topic.
                }


            }
            
        } catch (error) {
            console.error(`Error opening books ${folder} for topic ${topic}:`, error);
        }
    }
}

export function select(topic: string, open: number = opennature) : boolean {
    //select the topic from the topicarray.  
    //this will be used to get the topic from the array.  
    let fname = topic.trim();
    // this should be a book path.  Use as you would work on the project.  
    console.log("Selecting topic: " + fname);
    let fileUris = getMyUris(fname);
    console.log("Found file URIs: ", fileUris);
    let fileUri = fileUris.length > 0 ? fileUris[fileUris.length - 1] : null; //start with last entry..

    console.log(`Initial fileUri: ${fileUri}`);
    console.log(`Topic: ${topic}`);
    if (fileUri === null && !isNaN(Number(topic.slice(-8)))) {
        opend(topic);
    }


//	const fileUri = folderUri.with({ path: posix.join(folderUri.path, 'definitions.txt') });

    const found = alltopics.find((t) => t === topic);

    try{

        vscode.workspace.openTextDocument(fileUri).then(doc => {
            if (open & BOOK_OPEN_FILE && fileUri) {
                console.log(`Showing text document for fileUri: ${fileUri.fsPath}`);
                vscode.window.showTextDocument(doc, {preview: false}); //keep the document open in case of tab switch..

            }
                //keep selectionhistory, dont load twice.  
            if (!found){
                addToHistory(topic); //add the topic to the history.
            }
        });
        if (open & BOOK_OPEN_WEB) {
            webBook(topic); //open the web view for the topic.
        }

        //only add if we have data.  
        if (found) {
            currenttopic = topic;
            addToHistory(topic); //add the topic to the history.
            //this logic already exists in completion provider.  
            //using Book.selectionhistory to determine recency of topics.
//            sortRecency(); //sort the history by recency includ this as new topic..


            //read the book content if it exists.  
            let ext = getExtension(topic);
            console.log(`Extension for topic ${topic}: ${ext}`);
            if (ext !== undefined && ext !== 'txt' && fileUri !== null) {
                setTimeout(() => { //have to delay..
                    console.log(`Timeout for getting functions in file: ${fileUri.fsPath}`);
                    console.log(`Getting all functions in file: ${fileUri.fsPath}`);
                    getAllFunctionsInFile(fileUri).then((allfuncs) => {
                        //set data for base language to use for autocompletion and other purposes.
                        console.log(`Functions in ${fileUri.fsPath}:`, allfuncs);
    //                    setFunctions(allfuncs);
                        setArrayEntry('currentfunctions', allfuncs);
                        //update this topic as well..
                        let mydata = null;
                        if (!topicdata[topic]) {
                            topicdata[topic] = {
                                topic: topic,
                                data: {}
                            };
                            mydata = topicdata[topic];
                        }
                        else{
                            mydata = topicdata[topic];
                        }
                        if (!mydata.data["functions"]){
                            mydata.data["functions"] = [];

                        }
                        
                        if (!mydata.data["usedfunctions"]) {
                            mydata.data["usedfunctions"] = [];
                        }
                        //find used functions in Book topic..
                        //sort by all looked up..
                        mydata.data["usedfunctions"].sort((a, b) => a.date.localeCompare(b.date));
                        let tempusedfunctions = [];
                        for (const func of allfuncs) {
                            if (func && func.name){
                                const hasFunc = arrays['--'] && arrays['--'][func.name];
                                if (hasFunc) {
                                    let lastEntry = arrays['--'][func.name][-1];
                                    tempusedfunctions.push({func: func, topic: topic, book: arrays['--'][func.name], date: lastEntry.date, sortorder: lastEntry.sortorder});
                                }
                            }
                        }
                        tempusedfunctions.sort((a, b) => a.sortorder > b.sortorder ? 1 : -1);
                        //add the newly found used functions at the beginning of the list
                        mydata.data["usedfunctions"].insert(0, ...tempusedfunctions);

                        //functions not in book.. less prevalent listing..
                        allfuncs = allfuncs.filter(func => func && func.name && !(func.name in arrays['--']));

                        //allfuncs.sort((a, b) => a.name.localeCompare(b.name));
                        //keep same sort order..
                        mydata.data["functions"].insert(0, ...allfuncs);
                        
                        setArrayEntry('currentfunctions', mydata.data["functions"]); //update with 


                        console.log(`Current functions:`, getFunctions());
                    });
                    //log for now..
                    //use this for autocompletion on -- as well as storing for trey..

                }, 5000);
            }

            readBooksContent(fileUris, topic); //read the book content if it exists.  
            if (topic.startsWith("books/")) {
                topic = topic.substring("books/".length);
            }
            fileUris = getMyUris(fname, getBooksPath());
            //started using this, but really dont want leading books/
            readBooksContent(fileUris, topic);

            //should be in order of opened folder.  So last opened will be displayed, but if too many simultaneous folders are open, 
            //this could get confusing..
            //not sure if we should open book directory as well here..

            //open global or local book view.  
            openw(topic, fname, opennature);

            return true;
        }
    } catch (err) {
        console.error(`Error selecting topic ${topic}:`, err);
    }

    return false;

}

export async function readBooksContent(fileUris: vscode.Uri[], topic: string, depth : number = 0){
    let bookContent = [];
    if (topic && topicarray[topic] !== undefined) {
        //read the book content for the topic if it exists.
        bookContent = topicarray[topic];
    }
    for (const fileUri of fileUris) {
        if (fs.lstatSync(fileUri.fsPath).isDirectory()) {
            //recurse here to readBooksContent
            if (depth > 0) {
                const subUris = getMyUris('', fileUri.fsPath);
                await readBooksContent(subUris, topic, depth - 1);
            }


        }
        else{
            await vscode.workspace.openTextDocument(fileUri).then((document) => {
                let text = document.getText();
                console.log(`${fileUri.path} ... read`);
                // parse this.  
                if (text.length === 0){
                    console.log(`${fileUri.path} ... empty`);
                    let tempname = getFileName(fileUri.path);
                    let mydate = getFileDate(tempname);
                    if (mydate > 0){
                        //delete the file if it is empty and has a date.
                        //I think this should delete past files and still allow for create on open..
                        fs.unlinkSync(fileUri.fsPath); 
                        console.log(`${fileUri.path} ... deleted because empty and has date`);
                    }
                }

                //load book content for further processing.  This should add to vectra DB if doesnt exist?  
                let d = loadPage(text, fileUri.path, 0, topic);


            });
        }

        //start workers.  
//            Worker.initWorkers(context); //start the workers.

    
    }



    return bookContent;
}

export function pickTopic(selectedtopics : string[], defaultprompts: string[] = [], numtopics: number = 10, extendtopics: boolean = false, numentries: number = 10) : [string, string] {
    //pick a topic from the topicarray based on the sort order.
    //still need to improve when we have no selected topics.  
    let minsort = 1000000; //set to a large number.
    let retkey = "NONE";

    if (selectedtopics.length > 0){
        retkey = selectedtopics[0]; //set the key to the first topic.
    }


    if (!selectionhistory["**"]) {
        selectionhistory["**"] = [];
    }
    if (extendtopics || selectedtopics.length === 0){
        if (selectionhistory["**"].length > 0) {
            for (let i = selectionhistory["**"].length - 1; i > -1 && i > selectionhistory["**"].length - numtopics; i--) {
                if (topicarray[selectionhistory["**"][i]] !== undefined && topicarray[selectionhistory["**"][i]].length > 0) {
                    //sort the topics by date.  
                    selectedtopics.unshift(selectionhistory["**"][i]); //add the topic to the selected topics.
                    if (retkey === "NONE"){
                        retkey = selectionhistory["**"][i]; //set the key to the topic.
                    }


                }
            }


        }
    }
    if (retkey === "NONE"){

        //usually should have a selection history
        //for the session.  
        Object.keys(topicarray).forEach((key) => {
            if (topicarray[key] !== undefined) {
                //sort the topics by date.  
                if (topicarray[key].length > 0) {
                    if (topicarray[key][0].sortorder < minsort && 0.5 < (Math.random()*minsort)) { //pick a random topic with the lowest sort order.
                        retkey = topicarray[key][0].topic; //set the key to the topic with the lowest sort order.
                        minsort = topicarray[key][0].sortorder; //set the minsort to the sort order of the topic.
                    }
                }
            }
        });

    }
    let retdata = "";


    //deduplicate selectedtopics
    selectedtopics = Array.from(new Set(selectedtopics)); //remove duplicates from the array, keeps order.
//    selectedtopics.reverse(); //reverse the array so that the most recent topics are at the start..
    let i=0;

    //what date do we want to search from?  
    //just add all.  
    let mylist = [];

    let dedup = new Set(); //to keep track of unique items by their data.
    for (; i<selectedtopics.length && i< numtopics; i++) {
        if (topicarray[ selectedtopics[i] ] !== undefined) {
            retdata += "**" + selectedtopics[i] + "\n"; //add the topic to the data.
            retkey = selectedtopics[i]; //set the key to the topic.

            //only get 10 entries.. per topic
            let tentries = topicarray[ selectedtopics[i] ].length;
            let selectedentries = 0;
            for (let j=0; j<topicarray[ selectedtopics[i] ].length; j++) {
                //add date here.  
                let item = topicarray[ selectedtopics[i] ][j];
//                let filename = getUri(item.topic);
//				doc += `File: ${item.file}, Line: ${item.line}, Sort: ${item.sortorder}  \n`;
//                retdata += `Topic: [${item.topic}](${filename})  \n`;
//                retdata += `**${item.file}:${item.line}\n`;
//                retdata += `[${item.file}](${item.file}#L${item.line})  \n`;
                
//                retdata += item.data + "\n"; //add all data for the topic.
                //random number related to list length...
                if (Math.random() < ((numentries+selectedentries)/(tentries*2))){ //randomly add entries based on the number of entries for the topic.
                    //weight later entries more..
                    if (!dedup.has(item.data)) { //deduplicate the list. by data..
                        mylist.push(item);
                        selectedentries++;
                        dedup.add(item.data);
                    }
                }
            }
        }
    }

    //sort the mylist by date.
    mylist.sort((a, b) => {
        return a.date - b.date; //sort by date.
    });

    //get only a subset of results to avoid overwhelming the model and the user..
    for (let i=0; i<mylist.length; i++) {
        //add the date to the data.  
        //randomly return results?  
        let item = mylist[i];
//        retdata += `**${item.topic}\n`;
        retdata += `**${item.file}:${item.line}\n`;
        retdata += item.data + "  \n"; //add all data for the topic.
    }
    //for now returning all topic data in book.  
    return [retkey, retdata]; //return the topic and the data.
}

export async function gitChanges(topics: string[]) : Promise<string> {
    //get the git changes for the topic.  
    //this will be used to update the topic in the book.  
    //for now just return the changes for last topic.  
    //wait for this to complete and retrieve this file.  
    //> git --no-pager log -p --reverse -- book/20250429.txt > book/20250429.log

    const mytopicfile = topics[topics.length-1]; //get the topic file.
    const mytopiclogfile = mytopicfile + ".log"; //get the topic log file.

    //read this log file if exists. 
    const folderUri = workspaceUri;
    const fileUri = folderUri.with({ path: posix.join(folderUri.path, mytopiclogfile) });    
    const readData = await vscode.workspace.fs.readFile(fileUri);
    const readStr = Buffer.from(readData).toString('utf8');


    const terminal = vscode.window.createTerminal(`Ext Terminal #${NEXT_TERM_ID++}`);
    terminal.sendText("git --no-pager log -p --reverse -- " + mytopicfile + " > " + mytopiclogfile);
    terminal.sendText("; exit");
    

    return readStr;
}


//write to the book/source as needed.  
export async function write(request: vscode.ChatRequest, context: vscode.ChatContext) : Promise<[string, string]>{
    return ["NONE", "NONE"];    
}


//default GIT_BOOK
export async function read(prompt: string, mode: number = GIT_BOOK) : Promise<[string, string]>{
    //adjust request to include book context needed.  
//    return getBook();
    //only want pertinent context.  
    //latest selections etc.  
    //create sort order for toicarray.  
    //then retrieve topic information.  
    //find the topic in the topicarray if we have passed some
    let selectedtopics = findInputTopics(prompt); 
    console.log("READ topics: ", selectedtopics);

    sortArray(topicarray);

    //pick a topic to return.  
    //right now random.  
    //get all context from the topicarray.  
    //get from selectionhistory if exists.  
    let [topkey, topics] = pickTopic(selectedtopics); //get the topic from the topicarray.
    //find last topic and add all git changes.  
    console.log("PICK topic: ", topkey);
    console.log("PICK topics: ", topics);

    if (selectedtopics.length > 0 && topkey !== selectedtopics[selectedtopics.length-1]){
        selectedtopics.push(topkey); //add the topic to the list of selected topics.
    }

    if (mode & GIT_CODE){
        try {
            const folderUri = workspaceUri;
            const stat = await vscode.workspace.fs.stat(folderUri.with({ path: topkey }));
            //assume file exists if stats doesnt fail.  
            let git = await gitChanges(selectedtopics); //get the git changes for the topic.
            topics += git;  //add the git changes to the full context of topics.
        }
        catch (error) {
            console.error(`Error reading file: ${error}`);
        }
    }

    addQueryHistory({'query': prompt, 'expanded': '**' + selectedtopics.join('\n**'), 'response': topics}); //add the query and the expanded context to the query history.
    return [topkey, topics];


}

export function formatDate(date: Date = new Date()): string {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0'); // Months are 0-indexed
    const day = String(date.getDate()).padStart(2, '0');

    return `${year}${month}${day}`;
};

export function getBook(context: vscode.ExtensionContext | null = null) {
    loadBook(context);
    loadGenBook(context); //load the genbook if it exists.
}

export async function closeFileIfOpen(file:vscode.Uri) : Promise<void> {
    const tabs: vscode.Tab[] = vscode.window.tabGroups.all.map(tg => tg.tabs).flat();
    const index = tabs.findIndex(tab => tab.input instanceof vscode.TabInputText && tab.input.uri.path === file.path);
    if (index !== -1) {
        await vscode.window.tabGroups.close(tabs[index]);
    }
}

async function readFileNamesInFolder(path: string, includeDir: boolean = true): Promise<Array<string>> {
    let topicUri = getUri(path);
    let total = 0;
    let count = 0;
    let retarray = [];
    for (const [name, type] of await vscode.workspace.fs.readDirectory(topicUri)) {
        //what order does this come in?  Is it alphabetical?
        if (type === vscode.FileType.Directory) {
            const fileUri = topicUri.with({ path: posix.join(topicUri.path, name) });
            if (includeDir) {
                retarray.push(path + name); //add the directory name to the array.
            }

        }
        if (type === vscode.FileType.File) {
            const fileUri = topicUri.with({ path: posix.join(topicUri.path, name) });
            retarray.push(path + name); //add the file name to the array.
        }
    }
    return retarray;

}

async function readFilesInFolder(folder: vscode.Uri): Promise<{ total: number, count: number, page: string, genpage: string }> {
    let total = 0;
    let count = 0;
    let booknow = 0;
    let openpage = "";
    let allfiles = [];
    for (const [name, type] of await vscode.workspace.fs.readDirectory(folder)) {
        //what order does this come in?  Is it alphabetical?
        if (type === vscode.FileType.Directory) {
            const fileUri = folder.with({ path: posix.join(folder.path, name) });
            await readFilesInFolder(fileUri).then((result) => {
                total += result.total;
                count += result.count;
            });

        }
        if (type === vscode.FileType.File) {
            const fileUri = folder.with({ path: posix.join(folder.path, name) });
            allfiles.push(fileUri);
            let filePath = posix.dirname(fileUri.path);
            const stat = await vscode.workspace.fs.stat(folder.with({ path: filePath }));
            total += stat.size;
            count += 1;
        }
    }
    //sort reverse by path.
    //most recent at top.  
    allfiles.sort((fileA, fileB) => fileB.path.localeCompare(fileA.path));
    for (let i = 0; i < allfiles.length; i++) {
        const fileUri = allfiles[i];
        let altdate = 0;
        try{
            let stats = await vscode.workspace.fs.stat(fileUri);
            const modifiedDate = new Date(stats.mtime);
            //alt date in case this is not named correctly.
            let altdate = modifiedDate.getFullYear()*10000 + (modifiedDate.getMonth()+1)*100 + modifiedDate.getDate();
        } catch (error) {
            console.error(`Error reading file: ${error}`);
        }

        await vscode.workspace.openTextDocument(fileUri).then((document) => {
            let text = document.getText();
            console.log(`${fileUri.path} ... read`);
            // parse this.  
            if (text.length === 0){
                console.log(`${fileUri.path} ... empty`);
                let tempname = getFileName(fileUri.path);
                let mydate = getFileDate(tempname);
                if (mydate > 0){
                    //delete the file if it is empty and has a date.
                    fs.unlinkSync(fileUri.fsPath); 
                    console.log(`${fileUri.path} ... deleted because empty and has date`);
                }
            }

            let d = loadPage(text, fileUri.path, altdate);
            if (d.valueOf() > booknow) {
                booknow = d.valueOf(); //get the most recent date.
                openpage = fileUri.path;

                selectedtopic = currenttopic; //set selected topic
                
            }

//                console.log(text);
            // Optionally insert the text into the active editor
    //		insertTextIntoActiveEditor(text);
            /*
            closeFileIfOpen(fileUri).then(() => {
                console.log(`${fileUri.path} ... closed`);
            });
            */
        });

    }

    return { total, count, page: getBookPath() + "/" + booknow.toString(), genpage: getGenBookPath() + "/" + booknow.toString() };
}


export function getTopicFromFilePath(filePath: string, wsf: vscode.WorkspaceFolder = vscode.workspace.workspaceFolders?.[0]): string {
    // Extract the topic from the file path.
    // Assuming the topic is the filename without the extension.
    if (wsf) {
        if (filePath.startsWith(wsf.uri.path + "/")) {
            filePath = filePath.replace(wsf.uri.path + "/", "");
        }
    }


    return filePath; 
}

export function getFileName(filePath: string): string {
    //get the date of the file.  
    //get the filename without the extension and path.  
    let myName = posix.basename(filePath);
    return myName; //remove the extension.
}

function getFileDate(filePath: string): number {
    filePath = filePath.split(".")[0]; //remove the extension.
    if (!Number.isNaN(filePath)){
        return Number(filePath); //get the date of the file.  

    }
    else{
        //get date of the file
        const folderUri = workspaceUri;
//        mydate = d.getFullYear()*10000 + (d.getMonth()+1)*100 + d.getDate(); //use the current date in YYYYMMDD format if we have no other date.

//       const stat => await vscode.workspace.fs.stat(folderUri.with({ path: filePath }))
//        console.log((new Date(stat.mtime)).getFullYear() * 10000); //get the date of the file.
//       return (new Date(stat.mtime)).getFullYear() * 10000;

    }
    return 0;
}

function initArray(topic: string, array: {[key: string] : Array<BookTopic> | undefined} = topicarray) {
    if (!(topic in array) || array[topic] === undefined) {
        array[topic] = [];
    }
}

export function updatePage(filePath: string, text: string, linefrom: number = 0, lineto: number = 0, show: boolean = true, save: boolean = false) {
    //update the current page with the text and filePath.  
    //this will be used to update the current topic.  
    const folderUri = workspaceUri;
    // this should be a book path.  Use as you would work on the project.  
    const fileUri = folderUri.with({ path: posix.join(folderUri.path, filePath) });

    
    const copyUri = filePath.split("/").pop(); //last part of file path

    const mySettings = vscode.workspace.getConfiguration('mrrubato');	
    //do we need two copies?  
    try{
        const transcriptFolder = mySettings.get('transcriptfolder', 'C:\\devinpiano\\transcripts\\');
        fs.appendFileSync(posix.join(transcriptFolder, 'genbook\\' + copyUri), text + "\n", 'utf-8'); //write the text to the transcript folder for backup and analysis.
    }
    catch (error) {
        console.error(`Error writing file: ${error}`);
    }

    const genbookfolder = mySettings.get('genbookfolder', 'genbook');
    if (filePath.startsWith(genbookfolder)){
        //dont open just for logging.. just write..
        try {
            console.log('writing to ' + posix.join(folderUri.path, genbookfolder + "\\" + copyUri));
            fs.appendFileSync(posix.join(folderUri.fsPath, genbookfolder + "\\" + copyUri), text + "\n", 'utf-8');
        } catch (error) {
            console.error(`Error writing file: ${error}`);
        }
    }
    else{

        const wsEdit = new vscode.WorkspaceEdit();
        wsEdit.createFile(fileUri, { ignoreIfExists: true });
        vscode.workspace.applyEdit(wsEdit).then(() => {


            vscode.workspace.openTextDocument(fileUri).then((document) => {

                vscode.window.showTextDocument(document).then((editor) => {
                    /*
                const editor = vscode.window.visibleTextEditors.find(
                    (editor) => editor.document.uri.fsPath === document.uri.fsPath
                );   
                */     
        //        let editor = document.editor;
                    editor.edit(editBuilder => {
                        if (lineto === 0 && linefrom === 0) {
                            var firstLine = editor.document.lineAt(0);
                            var lastLine = editor.document.lineAt(editor.document.lineCount - 1);
                            var textRange = new vscode.Range(firstLine.range.start, lastLine.range.end);
                            editBuilder.replace(textRange, text); //replace the entire document with the new text.
                        }
                        else if (lineto === -1 && linefrom === -1){
                            //append to the end of the document.
                            var lastLine = editor.document.lineAt(editor.document.lineCount - 1);
                            var textRange = new vscode.Range(lastLine.range.end, lastLine.range.end);
                            editBuilder.insert(textRange.start, "\n" + text); //append the text to the end of the document.
                        }
                    }).then(() => {
                        // Optionally, you can show a message to indicate the file has been updated
                        if (save) {
                            editor.document.save();
                        }
                        if (!show) {
    //                        vscode.commands.executeCommand('workbench.action.closeActiveEditor');
                            setTimeout(() => {
                                vscode.commands.executeCommand("workbench.action.openPreviousRecentlyUsedEditor");                         
                            }, 400); //wait a second before going back to previous editor.

                        }
                        else{
                            //still go back to previous editor?  maybe not just boolean for more possibilities.
    //                        vscode.commands.executeCommand("workbench.action.openPreviousRecentlyUsedEditor");                         
                        }
                    });
                });
            });
        });
    }
}


async function fixVectraError(filePath: vscode.Uri){
    if (filePath.path in vectrafixes){
        //already tried to fix this file.  
    }
    else{
        vectrafixes[filePath.path] = true; //mark this file as fixed.
        try {
            const fileContentBytes = await vscode.workspace.fs.readFile(filePath);
            // If it's a text file, convert to string
            const fileContentString = Buffer.from(fileContentBytes).toString('utf8');
            // Remove the last characters until we find a valid JSON structure
            const jsonEndIndex = fileContentString.indexOf('}]}');
            if (jsonEndIndex !== fileContentString.length - 3) {
                // If the end of the JSON structure is not at the end of the file, truncate it
                const fixedContent = fileContentString.substring(0, jsonEndIndex + 3);
                // Write the fixed content back to the file
                await vscode.workspace.fs.writeFile(filePath, Buffer.from(fixedContent, 'utf8'));
                console.log(`Fixed vectra error in file: ${filePath.path}`);
                
            }
        } catch (error) {
            vscode.window.showErrorMessage(`Error reading file: ${error.message}`);
        }
    }
}

export async function getChat(input: string, model: string = ollama_model) : Promise<string> {
    let response = await chat(
        model,
//            model: 'granite3.3:8b',

        [
            { role: 'system', content: `Answer the Query to the best of your ability.  ` },
            { role: 'user', content: `::QUERY::  \n
                ${input} \n
                ::ANSWER:: \n
            ` }
        ]
    );
    return response["message"]["content"];
}


export async function getExpanded(input : string, MAX_MULT: number = 3) : Promise<string> {
    //expand the input by a factor of MAX_MULT.
    //use exp(number) to determine how much to expand.  
    let expansionfactor = Math.exp(MAX_MULT);   
     //get the summary of the chunks.  
    //this will be used to summarize the book.
    let expanded = input;
    let expandme = await chat(
        ollama_model,
//            model: 'deepseek-coder-v2:latest',
        //deepseek-r1:latest 
        //granite-code:latest
        //codegemma:latest 
        //model: 'gemma3n:latest',
        //model: 'gemma3:4b',
//            model: 'granite3.3:8b',

        [
            { role: 'system', content: `You are expanding a brief summary of text 
                and creating an expanded version.  ::ABRIDGED VERSION::\n**MYTOPIC\n Brief text which is being expanded.  
                ::EXPANDED VERSION::  **MYTOPIC\nExpanded explanation which is significantly longer than the original brief text. Roughly $$${expansionfactor.toFixed(2)} times the size.
                **ADDITIONALTOPIC\nWhen creating the expanded version, the same writing style and syntax as the original is used.  It continues on below ` },
            { role: 'user', content: `::ABRIDGED VERSION::\n
                ${input}\n
                ::NOTES::\n
                Using the above I have expanded the content to include more details, examples, and explanations.
                Here is the expanded version.  I tried to use about ${(expansionfactor*input.length/4).toFixed(2)} words.\n
                ::EXPANDED VERSION::\n` }
        ]
    );
        if (expandme["message"]["content"] === undefined){
            console.log("Error expanding content.");
            return input; //return the original input if there was an error.
        }        
        return expandme["message"]["content"];
}

export async function getSummary(input : string, CTX_WND: number = 100000) : Promise<string> {
    //get the summary of the chunks.  
    //this will be used to summarize the book.
    let chunks = await getChunks(input, CTX_WND); //get the chunks from the book.

    let summary = "";
    let sumchunk = [];
    for (let i=0; i<chunks.length-1; i++) {
        //send this chunk to the summarization model.  
        let summary = await chat(
            ollama_model,
//            model: 'deepseek-coder-v2:latest',
            //deepseek-r1:latest 
            //granite-code:latest
            //codegemma:latest 
            //model: 'gemma3n:latest',
            //model: 'gemma3:4b',
//            model: 'granite3.3:8b',
    
            [
                { role: 'system', content: `You are a rearranging large pieces of text 
                    and creating abridged versions.  ::FULL VERSION::  Indicates the full text which is being abridged.  
                    ::ABRIDGED VERSION::  The abridged version is only slightly shorter than the original text. Roughly half the size.  
                    When creating the abridged version, the same writing style and syntax as the original is used.  ` },
                { role: 'user', content: `::FULL VERSION::  \n
                    ${chunks[i]}
                    ${chunks[i+1]} \n 
                    After analyzing the above, 
                    here is a shortened version of the same content.  \n
                    ::ABRIDGED VERSION::\n` }
            ]
        );
        sumchunk.push(summary["message"]["content"]); //add the summary to the array.
        console.log(`Summary for chunk ${i/CTX_WND}: ${summary}`);
    }
    if (sumchunk.length > 1) {
        //recursively join the summaries together.
        //will this be good or just a mess?  
        //we are n*(n+1)/2 here.  Time is the constraint.  
        //dependent on how long the summaries are.  
        console.log(`Summarizing ${sumchunk.length} summaries...`);
        summary = sumchunk.join("  \n"); //join the summaries together.
        return getSummary(summary, CTX_WND); //recursively summarize the summaries.
    }
    else{
        summary = chunks[0]; //just return the first chunk.
    }
    return summary;
}

//option to get in date order or topic order.  
export async function getChunks(text: string, CTX_WND: number = 5000) : Promise<Array<string>> {
    //summarize piece by piece.  
    let numchunks = Math.ceil(text.length / CTX_WND); //number of chunks to summarize.
    let chunks = [];
    let i = 0;
    for (i=0; i<text.length; i+=CTX_WND) {
        let end = text.indexOf('\n', (i+1)*CTX_WND);
        //maybe \n** is a better end of chunk.
        if (end === -1) {
            if (text.length < (i+2)*CTX_WND) {
                end = text.length-CTX_WND; //if no newline found, take the rest of the string
            }
            else{
                end = end - (i+1)*CTX_WND; //if no newline found, take the rest of the string
            }

        }
        //adjust chunk to lines, or perhaps next topic, not sure.  
        let chunk = text.substring(i, i + CTX_WND + end);
        chunks.push(chunk); //add the chunk to the array.
    }
    if (i < text.length) {
        //add the last chunk if there is any remaining text.
        chunks.push(text.substring(i));
    }
    return chunks;
}    


export function getReadableName(name: string, line: number = 0) : string {
    //this will be used to get a readable name for the topic.
    let ret = name;
    //try to open the topic file and read the first line.
    let fidx = ret.lastIndexOf("/");
    if (fidx !== -1) {
        ret = ret.slice(fidx + 1); //get the file name.
    }
    if (line > 0){
        let extidx = ret.lastIndexOf(".");
        if (extidx !== -1) {
            ret = ret.slice(0, extidx); //remove txt extension.  
        }

        //insert spaces for YYYY mm dd
        if (ret.length === 8 && !isNaN(Number(ret))) {
            ret = ret.slice(0,4) + " " + ret.slice(4,6) + " " + ret.slice(6,8);
        }
        ret = ret + " line " + line.toString();
    }
    return ret;
}


export function loadGenBook(context: vscode.ExtensionContext | null = null) {
    //load the genbook from the workspace to get additional frequency information.  
    //readAllFiles..
    //this will be used to load the genbook from the workspace.
    //also clean genbook of any files which are empty..
    const genbookUri = getGenBookUri();
    readFilesInFolder(genbookUri).then((result) => {
        console.log(`GenBook loaded: ${result.count} files, ${result.total} bytes, most recent page: ${result.page}, genpage: ${result.genpage}`);


    });

    

}


function getLinkCommand(link: string){
    //this will return the link command for the given link.
    //for now, just return the link itself.
    //find last colon
    let vars = [{ link: link }];
    return `command:mrrubato.mytutor.link?${encodeURIComponent(JSON.stringify(vars))}`;
    return `command://@mr/link=${link}`;
    //(copilot://@mr/link?)
    return `copilot://@mr/link?link=${link}`;
    return link;

}
//format is for what window..
export async function markdown(prompt: string, format: number =1) : Promise<string> {
    //this just adjustst the base string to include links to markdown files.  
    //replace **topic with [topic](topic.md)
    //replace #link with [link](link)
    console.log(`Markdown prompt: ${prompt}`);

    const folderUri = workspaceUri;
    let prevURL = "";
    let marked = prompt.replace(/(\*\*|\n\#)(\S+)/g, (match, p1, p2) => {
        // p1 is either ** or #
        // p2 is the topic or link 
        let fname = p2;
        let fileUri = folderUri.with({ path: posix.join(folderUri.path, fname) });
       // this should be a book path.  Use as you would work on the project.  
        if (p1 === "\n#"){

                if (p2.startsWith(":")){
                    p2 = prevURL + p2;
                }
                else{
                    let lastColon = p2.lastIndexOf(":");
                    if (lastColon > 10){
                        prevURL = p2.substring(0, lastColon);
                    }
                    else{
                        prevURL = p2;
                    }
                }
                let linkText = p2.replace(/\|/g, "\\|"); 
                return `\n[#${linkText}](${getLinkCommand(p1+p2)})  `; //return the markdown link.
        }
        else{
            let colon = p2.lastIndexOf(":");
            if (colon !== -1) {
                //this is a file:line reference.  Book page..

                let fname = p2.slice(0, colon); //get the file name.
                //check if file exists.  

        
                let line = p2.slice(colon + 1); //get the line number. 
                line = line.trim(); //remove any whitespace from the line number.

                if (fname.length > 1){
                    //only do this with actual name.. not blank : 
                    //remove folder from file name.  Why do we have to do this???
                    p2 = p2.replace(folderUri.path + "/", ""); //remove the folder path from the file name for display purposes.  
                    fname = fname.replace(folderUri.path + "/", ""); //remove the folder path from the file name for display purposes.
    //				let fileUri = getUri(fname);
                    let fileUri = folderUri.with({ path: posix.join(folderUri.path, fname) });
                    //check if valid too expensive..
//                    if (fs.existsSync(fileUri.fsPath)) {
                        //file exists, return the link.
//                    }
                    //need to rewrite dates to something else..
                    if (line.length > 0 && !isNaN(Number(line))){
                        let readablename = getReadableName(p2, line);
                        return `[${p1}${readablename}](${fileUri}#L${line})  `; //return the markdown link.
                    }
                    else{
                        return `[${p1}${fname}]`; //return the markdown link.
                    }
                }
//                return `[${p1}${p2}](${fname}#L${line})`; //return the markdown link.
            }
            //try to detect generated markdown unrelated to file.  
            //check for a topic that exists.  
            //maybe make a smart search for a topics that exists or similar vectors and their files.  
            if (p2 in topicarray) {
                p2 = p2.replace(folderUri.path + "/", ""); //remove the folder path from the file name for display purposes.  
                let readablename = getReadableName(p2);
                return `[${p1}${readablename}](${fileUri})  `; //return the markdown link.
//                return `[${p1}${p2}](${fileUri.path})`; //return the markdown link.
            }
            return match; //return the original match if file does not exist.

        }
    });
    marked = marked.replace(/(\$\$)(\S+)/g, (match, p1, p2) => {
        // p1 is $$
        //need some logic here for $$ variable replacement.  
        // p2 is the topic or link 
        let fname = p2;
       // this should be a book path.  Use as you would work on the project.  
        let colon = p2.lastIndexOf(":");
        if (colon !== -1) {
            //this is a file:line reference.  Book page..

            let fname = p2.slice(0, colon); //get the file name.
            //check if file exists.  
            if (fname.length === 8 && !isNaN(Number(fname))) {
                fname = "book/" + fname + ".txt"; //assume its a date file.
            }
            let fileUri = folderUri.with({ path: posix.join(folderUri.path, fname) });
    
    
            let line = p2.slice(colon + 1); //get the line number. 
            //remove folder from file name.  
            p2 = p2.replace(folderUri.path + "/", ""); //remove the folder path from the file name for display purposes.  
            //need to rewrite dates to something else..
            return `[${p1}${p2}](${fileUri.path}#L${line})`; //return the markdown link.

        }
        else{
            let readablename = getReadableName(p2); //only using for TTS really..
            return `[${p1}${readablename}](${getLinkCommand(p1+p2)})`; //return the markdown link.

        }
    });

    //could be others as well.. not sure why /^ syntax doesnt work in this function..
    marked = marked.replace(/(\n~~|\n@@)(.*)/g, (match, p1, p2) => {
        // p1 is $$
        //need some logic here for $$ variable replacement.  
        // p2 is the topic or link 
        console.log(`Processing line with type: ${p1} and info: ${p2}`);
        let type = p1;
        let info = p2;
        return `[${type}](${getLinkCommand(type+info)})${info}`; //return the markdown link.

    });
    
    //$$ is math block in markdown..
    marked = marked.replace(/\$/g, () => '\\$'); //escape dollar signs
   console.log(`Marked content: ${marked}`);
    return marked;

}

export async function ask(prompt: string) : Promise<string> {
    //this will be used to ask a question about the book.  
    //for now just return the prompt.
    let originalb = await read(prompt, GIT_BOOK);
//    let summary = await getSummary(originalb[1], 5000); //get the summary of the chunks.
    //not efficient, maybe just get end of book..
    let summary = originalb[1].slice(-10000); //just take the end of the book for context.
    //context window is small I think..
    let response = await getChat(summary + "\n\n\n" + prompt + "==\n");
    addQueryHistory({ query: prompt, expanded: prompt, response: response }); //add the query and response to the history.
    return response;
}

export async function summary(prompt: string) : Promise<string> {
    //this will be used to find similar topics in the book.  
    //for now just return the topics in the book.
    //should have just topice really expecting.  

    //read the original topics only.  
    let originalb = await read(prompt, GIT_BOOK);

    let sim = await similar(prompt); //get the similar topics from the book.
    let topics = [];
    let expandedprompt = prompt;
    let simdata = "";
    for (let i=0; i<sim.length; i++) {
        let topic = sim[i].topic;
        simdata += "$$" + sim[i].date + ':' + sim[i].line + '  \n' + sim[i].data + "  \n"; //add the topic data to the simdata.
        if (topics.includes(topic)){
            //line is different, but topic is the same.
            continue; //skip duplicate topics.
        }
        topics.push(topic);
        if (expandedprompt.indexOf("**" + topic) !== -1){
            continue; //skip duplicate topics.
        }
        expandedprompt = "**" + topic + "  \n" + expandedprompt; //add the topic to the prompt.
    }

    //read the prompt and similar topics.  
//    let b = await read(prompt, GIT_BOOK);

    //large context window.  testing gemma3n:latest
    let originalsummary = await getSummary(originalb[1], 50000); //get the summary of the chunks.
    console.log(`Original Summary: ${originalsummary}`);

    //use original if we have some data..
    if (originalsummary.length < 300){
        let combined = await getSummary(simdata + '\n' + originalb[1], 50000); //get the summary of the chunks.
        console.log(`Similar Summary: ${combined}`);

        if (combined.length < 500){
            let b = await read(prompt, GIT_BOOK);
            let expandedsummary = await getSummary(b[1], 50000); //get the summary of the chunks.
            console.log(`Expanded Summary: ${expandedsummary}`);
            return expandedprompt + "  \n" + expandedsummary + '\n\n';
        
        }
        return prompt + "  \n" + combined + '\n\n';
    }
    else{
        return prompt + "\n" + originalsummary + '\n\n'; // + expandedsummary;
    }
}


export async function expandPrompt(prompt: string) : Promise<string> {
    //expand the prompt to include more context.
    //for now just return the prompt.
    return Promise.resolve(await getExpanded(prompt, 3)); //exponential expansion
    return Promise.resolve(prompt);
}

export async function similar(prompt: string) : Promise<Array<BookTopic>> {
    //this will be used to find similar topics in the book.  
    //for now just return the topics in the book.
    //expansion not working..
    let expandedprompt = prompt; //await expandPrompt(prompt); //expand the prompt to include more context.
//    let selectedtopics = findInputTopics(prompt + "\n" + expandedprompt); 
    let selectedtopics = findInputTopics(prompt);
    console.log("SIMILAR Selected topics: ", selectedtopics);
    let bvFolder = getUri(bookvectorFolder);
    let pathParts = [];
    if (selectedtopics.length === 0) {
        //if no topics selected, return all topics.
    }
    else{
        for (let i=0; i<selectedtopics.length; i++) {
            if (topicvectorarray[selectedtopics[i]] !== undefined) {
                //for now use first defined topic vector array.
                pathParts.push(selectedtopics[i].split("/"));

            }
        }

    }
    if (pathParts.length === 0) {
        //if no path parts, use global index.
        pathParts.push([""]);
    }
    let model = 'nomic-embed-text'; //default model to use for embedding.
    //here only pass expanded prompt.. otherwise too much bias to the ** topics.
    console.log(`Query: ${prompt}, Expanded: ${expandedprompt}`);
    let vec = await getVector(expandedprompt, model);
    console.log(`Vector: ${vec}`);

    let ret = [];
    let ret2 = [];
    for (let j=0; j<pathParts.length; j++){
        for (let i=0; i<pathParts[j].length+1; i++) {
            let sub1 = pathParts[j].slice(0, i).join('/');
            //what is teh second parameter here?  
            //looks like we are doing some form of FT search not sure how to enable..
            //wink-bm25-text-search
            try {
                if (sub1 in topicvectorarray) {
                    //get more results from closer path or less?  
                    //isBM25TextSearchEnabled
                    let res = await topicvectorarray[sub1].queryItems(vec, prompt, i + 2); 
                    if (res.length > 0) {
                        for (const result of res) {
                            //only add results with more than 50 characters. quite a bit of noise otherwise.
                            if ((result.item.metadata.data as string).length > 50){ 
                                ret.push(result.item.metadata); //should be BookTopic type.
                                console.log(`ret [${result.score}]\n ${result.item.metadata.data}`);
                            }
                        }
                        for (const result of res) {
                            //only add results with more than 50 characters. quite a bit of noise otherwise.
                            ret2.push(result.item.metadata); //should be BookTopic type.
                            console.log(`ret2 [${result.score}]\n ${result.item.metadata.data}`);
                        }    
                    } else {
                        console.log(`No results found.`);
                    }
                }
            }
            catch (err) {
                console.error(`Error querying index for topic ${sub1}: ${err.message}`); //create the folder if it does not exist.
                //check for vectra error at end of file and fix.  

                console.log(`${topicvectorarray[sub1].folderPath} does not exist, creating new index.`);
                //remove up to }]}
                fixVectraError(vscode.Uri.file(posix.join(bvFolder.path.slice(1), sub1, "index.json")));
            }
        }
    }

    console.log(`1st Query: ${prompt}, Expanded: ${expandedprompt}`);
    if (ret.length < 6) {
        //try ret2 for more results.  
        for (let i=0; i<ret2.length; i++) {
            //mark as secondary result..
            let r = { ... ret2[i] }; //copy object.
            r.data = r.data.slice(0, r.topic.length + 2) + "\n_V2_\n" + r.data.slice(r.topic.length + 2); //add topic at start.
            ret.push(r);
            if (ret.length >= 6) {
                break;
            }
        }
    }
    //add ftsindex results if there are none with similar text.  
    //check text results with high similarity via uFuzzy.  
    if (ret.length < 10) {
        /*
        console.log(`Fuzzy searching for more results... ${alltopicdata.length} topics available.`);        
        let ftsresults = fuzzysort.go(prompt, alltopicdata, { keys: ['topic', 'data'] });
        //need to deduplicate here?          
        for (let i=0; i<ftsresults.length && i<10; i++) {
            //mark as fuzzy result..
            //this not getting very good results..
            if (ftsresults[i].score > 0.15){ //only add if score is reasonable.}
                let r = { ... ftsresults[i].obj }; //copy object.
                r.data = r.data.slice(0, r.topic.length + 2) + "\n_V2_\n" + r.data.slice(r.topic.length + 2); //add topic at start.
                ret.push(r);
                console.log(`FTS Result: ${ftsresults[i].obj.data}  Score: ${ftsresults[i].score}`);
    //            metadata: {data: topic.data, date: topic.date, file: topic.file, line: topic.line, topic: topic.topic},
                if (ret.length >= 10) {
                    break;
                }
            }
        }
            */
        let ftsresults = ftsindex.search(prompt);
        for (let i=0; i<ftsresults.length; i++) {
            console.log(`FTS Result: ${ftsresults[i]}`);
            let r = (ftsresults[i] as string); //copy object.
            
            let top = r.slice(0, r.indexOf(":"));
            let l = Number(r.slice(r.indexOf(":") + 1));
            let topicdata = alltopicdata.filter((t) => t.topic === top && t.line === l);
            console.log(`FTS Topic Data: ${JSON.stringify(topicdata)}`);
            if (topicdata.length > 0){
                let tdata = { ... topicdata[0]}; //copy object.
                let fidx = tdata.data.indexOf(prompt.slice(2).trim()); //just to use prompt variable.
                if (fidx > -1){
                    console.log(`FTS Match in data: ${tdata.data.slice(fidx-50, fidx+50)}`);
                    let offseta = fidx - 150 > tdata.topic.length + 2 ? fidx - 150 : tdata.topic.length + 2;
                    tdata.data = "**" + tdata.topic + " \n_FT2_\n" + tdata.data.slice(offseta, fidx+150); //add topic at start.
                }
                else{
                    tdata.data = tdata.data.slice(0, tdata.topic.length + 2) + "\n_FT_\n" + tdata.data.slice(tdata.topic.length + 2);
                }
                ret.push(tdata);
            }
            //add to return array.  item.metadata = 
//            metadata: {data: topic.data, date: topic.date, file: topic.file, line: topic.line, topic: topic.topic},
        }

    }

    //deduplicate ret array.  
    for (let i=0; i<ret.length; i++) {
        for (let j=i+1; j<ret.length; j++) {
            //same file and line number. no need to duplicate.  
            if (ret[i].file === ret[j].file && ret[i].line === ret[j].line) {
                ret.splice(j, 1);
                j--;
            }
        }
    }
    
    let today = new Date();
    let todaydate = today.getFullYear()*10000 + (today.getMonth()+1)*100 + today.getDate();
    ret.push({topic: "EXPANDED", data: expandedprompt, date: todaydate, file: "", line: 0}); //add the prompt as the first item.

    addQueryHistory({'query': prompt, 'expanded': expandedprompt}); //add to query history.
    console.log(`Similar Query: ${prompt}, Expanded: ${expandedprompt}`);
    return ret;

}


import * as http from 'http';
export function getVector(
  text: string,
  model: string = 'nomic-embed-text',
  timeoutMs: number = 30_000
): Promise<number[]> {
  const payload = JSON.stringify({ model, input: text });

  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        hostname: '127.0.0.1',
        port: 11434,
        path: '/api/embed',
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Length': Buffer.byteLength(payload),
        },
        timeout: timeoutMs,
      },
      (res) => {
        let data = '';
        res.on('data', (chunk) => (data += chunk));
        res.on('end', () => {
          if (res.statusCode && res.statusCode >= 400) {
            return reject(new Error(`Ollama HTTP ${res.statusCode}: ${data}`));
          }
          try {
            const parsed = JSON.parse(data);
            if (!parsed.embeddings?.length) {
              return reject(new Error(`No embeddings returned for "${model}"`));
            }
            resolve(parsed.embeddings[0]);
          } catch (err) {
            reject(err);
          }
        });
      }
    );

    req.on('timeout', () => {
      req.destroy(new Error(`Ollama embed timed out after ${timeoutMs}ms`));
    });
    req.on('error', reject);

    req.write(payload);
    req.end();
  });
}



export interface ChatMessage {
  role: 'system' | 'user' | 'assistant';
  content: string;
}

export interface ChatResponse {
  model: string;
  message: ChatMessage;
  done: boolean;
  error?: string;
}

export function chat(
  model: string = 'llama3.2',
  messages: ChatMessage[],
  timeoutMs: number = 60_000
): Promise<ChatResponse> {
  const payload = JSON.stringify({
    model,
    messages,
    stream: false,
  });

  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        hostname: '127.0.0.1',
        port: 11434,
        path: '/api/chat',
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Length': Buffer.byteLength(payload),
        },
        timeout: timeoutMs,
      },
      (res) => {
        let data = '';
        res.on('data', (chunk) => (data += chunk));
        res.on('end', () => {
          try {
            const parsed = JSON.parse(data) as ChatResponse;
            if (res.statusCode && res.statusCode >= 400) {
              return reject(new Error(`Ollama HTTP ${res.statusCode}: ${parsed.error || data}`));
            }
            if (parsed.error) {
              return reject(new Error(`Ollama error: ${parsed.error}`));
            }
            if (!parsed.message?.content) {
              return reject(new Error(`Unexpected response from Ollama: ${data}`));
            }
            resolve(parsed);
          } catch (err) {
            reject(err);
          }
        });
      }
    );

    req.on('timeout', () => {
      req.destroy(new Error(`Ollama chat timed out after ${timeoutMs}ms`));
    });
    req.on('error', reject);

    req.write(payload);
    req.end();
  });
}
/*
async function getVector(text: string, model: string = 'nomic-embed-text') {
    //get vector from text.  
    //>ollama pull nomic-embed-text

    console.log(`Getting vector for text: ${text}`);
//    const ollama = new Ollama({ host: 'http://127.0.0.1:11434' });

    let embedding = await Promise.race([
        oll.embed({ model: model, input: text }), 
        new Promise<never>((_, reject) =>
        setTimeout(() => reject(new Error('Ollama embed timed out after 20s')), 20_000)
    )]);
    console.log(`Embedding received: ${JSON.stringify(embedding)}`);
    return embedding["embeddings"][0]; //return the embedding vector.

}
*/

async function addVectorData(topic: BookTopic) {
    //check if we have a vector index for this topic.
    //if not, create one.
    let pathParts = topic.topic.split("/");
    let bvFolder = getUri(bookvectorFolder);
    if (topicvectorarray[topic.topic] === undefined) {

        //init global index
        try{
            //create a global index for all topics.
            if ("" in topicvectorarray){
                    
            }
            else{
                topicvectorarray[""] = new LocalIndex(posix.join(bvFolder.path.slice(1), "")); //create a new index for global use.  
                if (!await topicvectorarray[""].isIndexCreated()) {
                    //if the index does not exist, create it.
                    await topicvectorarray[""].createIndex();
                }
            }
        }
        catch (err) {
            console.error(`Error creating global index: ${err.message}`); //create the folder if it does not exist.
        }

        //get name from topic.  
        //maybe want to create an index by first subfolder or second etc.  
        if (pathParts.length > 1) {
            const folderUri = bvFolder.with({ path: posix.join(bvFolder.path, pathParts.slice(0,-1).join('/')) });

            //console.debug(`Creating folder: ${folderUri.path}`);
            try{
                //why are we getting a leading slash?  posix.join should not do this.
            fs.mkdirSync(folderUri.path.slice(1), { recursive: true });
            }
            catch (err) {
                console.error(`Error creating directory: ${err.message}`); //create the folder if it does not exist.
            }

            try{

                topicvectorarray[topic.topic] = new LocalIndex(posix.join(bvFolder.path.slice(1), topic.topic)); //create a new index for the topic.
                if (!await topicvectorarray[topic.topic].isIndexCreated()) {
                    //if the index does not exist, create it.
                    await topicvectorarray[topic.topic].createIndex();
                }
            }
            catch (err) {
                console.error(`Error creating index for topic ${topic.topic}: ${err.message}`); //create the folder if it does not exist.
            }
            //create index for each subfolder, lets start at two entries? 
            //some unnecessary duplication here, but maybe worth?  
            //So we have #folders worth of indexes along with #topics.  
            for (let i=1; i<pathParts.length; i++) {
                let sub1 = pathParts.slice(0, i).join('/');
                if (!(sub1 in topicvectorarray)) {
                    //this will fail if we have a topic with the name index.json perhaps
                    try{
                        topicvectorarray[sub1] = new LocalIndex(posix.join(bvFolder.path.slice(1), sub1)); //create a new index for the subfolder.
                        if (!await topicvectorarray[sub1].isIndexCreated()) {
                            //if the index does not exist, create it.
                            await topicvectorarray[sub1].createIndex();
                        }
                    }
                    catch (err) {
                        console.error(`Error creating index for subfolder ${sub1}: ${err.message}`); //create the folder if it does not exist.
                    }
                }

            }
        }
        else{
            try{
                topicvectorarray[topic.topic] = new LocalIndex(posix.join(bvFolder.path.slice(1), topic.topic)); //create a new index for the topic.
                if (!await topicvectorarray[topic.topic].isIndexCreated()) {
                    //if the index does not exist, create it.
                    await topicvectorarray[topic.topic].createIndex();
                }

            }
            catch (err) {
                console.error(`Error creating index for topic ${topic.topic}: ${err.message}`); //create the folder if it does not exist.
            }
        }
    }


    if (topic.data.length > 1000) {
        let lines = topic.data.split("\n");
        //split into chunks and add entry for each chunk.  
        
    }
    let checkexisting = await topicvectorarray[topic.topic].listItemsByMetadata({
        data: topic.data, date: topic.date, file: topic.file, line: topic.line, topic: topic.topic
        //this should get the last occurrence of this data when vector file is created.  
    });

    let timelag = new Date();
    timelag.setDate(timelag.getDate() - 270); //set the time lag to 9 months ago.
    let checkdate = timelag.getFullYear()*10000 + timelag.getMonth()*100 + timelag.getDate();

    //to high frequency
//    console.debug(`Checking existing items for topic ${topic.topic}:`, checkexisting);

    alltopicdata.push(topic); //add to all topic data for ftsindex.
    //insert the item into the ftsindex as well.  
    ftsindex.add(topic.topic + ':' + topic.line, topic.data);

    if (checkexisting.length > 0) {
        //assume it is already there.  Duplicate data.  No need to add again.  
        //randomly upsert if the topic is older than 9 months.  
        //this may be problematic not sure how well this upsert is working.  
        //not sure if this works or not...
        //too much trouble to check now.  
        //dont think I need this, if we are checking the date as well.  
/*        
        let upsert = true;
        for (let i=0; i<checkexisting.length; i++) {
            let tempdate = parseInt(String(checkexisting[0].metadata.date)); //get the date from the existing item.
            if (tempdate > checkdate) {
                upsert = false;
            }
        }
        if (upsert){
            let timelag = new Date();
            checkdate = timelag.getFullYear()*10000 + timelag.getMonth()*100 + timelag.getDate();
            //only upsert every 9 months or so.
            topicvectorarray[topic.topic].upsertItem({
                vector: await getVector(topic.data),
                metadata: {str: topic.data, date: checkdate, file: topic.file, line: topic.line, topic: topic.topic},
            }); //insert the item into the index.
        }
*/
    }
    else{
        topicvectorarray[topic.topic].upsertItem({
            vector: await getVector(topic.data),
            //sort order not used.  
            metadata: {data: topic.data, date: topic.date, file: topic.file, line: topic.line, topic: topic.topic},
        }); //insert the item into the index.


        //update global index as well.  
        await topicvectorarray[""].upsertItem({
            vector: await getVector(topic.data), 
            metadata: {data: topic.data, date: topic.date, file: topic.file, line: topic.line, topic: topic.topic},
        }); //insert the item into the index.


        for (let i=1; i<pathParts.length; i++) {
            let sub1 = pathParts.slice(0, i).join('/');
            await topicvectorarray[sub1].upsertItem({
                        vector: await getVector(topic.data), 
                        metadata: {data: topic.data, date: topic.date, file: topic.file, line: topic.line, topic: topic.topic},
                    }); //insert the item into the index.

        }


    }

}

export function loadPage(text: string, filePath: string, altdate: number=0, bookname : string = "", reload=false): Number {
    //get the completions from the text.  
    //each topic or comment should be parsed and added to 
    //completions...
    let topicpath = getTopicFromFilePath(filePath);
    console.log("Topic Path: " + topicpath);
    let filename = getFileName(filePath);

    currenttopic = filename.split(".")[0]; //default topic is the file name.

    let mydate = getFileDate(filename); //get the date of the file.    

    if (bookname !== "") {
//        altdate = getFileDate(filename);
//        currenttopic = bookname;
        if (!(bookname in topicarray) || topicarray[bookname] === undefined) {
            topicarray[bookname] = [];
        }
        //add bookname as a prefix to the current topic.
        if (mydate !== 0){
            //date file
        }
        else{
            //use bookname folder as a prefix for the current topic.
            currenttopic = bookname + "/" + currenttopic;
        }
    }

    if (!(currenttopic in topicarray) || topicarray[currenttopic] === undefined) {
        topicarray[currenttopic] = [];
    }

    if (mydate === 0 && altdate !== 0){
        mydate = altdate; //use the alternate date if we have one.
    }
    if (mydate === 0){
        let d = new Date();
        mydate = d.getFullYear()*10000 + (d.getMonth()+1)*100 + d.getDate(); //use the current date in YYYYMMDD format if we have no other date.
    }

    const date = new Date(mydate.toString().slice(0,4) + "-" + mydate.toString().slice(4,6) + "-" + mydate.toString().slice(6,8)); //convert YYYYMMDD to Date object.

    // Get Unix timestamp in seconds
    const unixTimestamp = Math.floor(date.getTime() / 1000);


    let booktopic = {"file": filePath, "_": "**", "**": bookname, ":": 0, "..": unixTimestamp, 
                                    "topic": bookname, "line": 0, "date": mydate, "sortorder": 0, "data": ""};

    let mypage = {"file": filePath, "_": "**", "**": currenttopic, ":": 0, "..": unixTimestamp, 
                                    "topic": currenttopic, "line": 0, "date": mydate, "sortorder": 0, "data": ""};
    //adjust sortorder based on order of occurrence for now. 
    let mytopic = {"file": filePath, "_": "**", "**": currenttopic, ":": 0, "..": unixTimestamp, 
                                    "topic": currenttopic, "line": 0, "date": mydate, "sortorder": 0, "data": ""};
    let subtopic = {"file": filePath, "_": "> ", "**": currenttopic, ":": 0, "..": unixTimestamp, 
                                    "topic": currenttopic, "line": 0, "date": mydate, "sortorder": 0, "data": ""};

    let strs = text.split("\n");
    let tkey = currenttopic;
    let topicstart = {};
    keyfind: for (let j=defmap.length-1; j>=0; j--) {
        for (const [key, val] of Object.entries(defmap[j])) {
            topicstart[key] = []; //initialize the topic start array.
        }
    }
    mypage.data = text;
  
    for (let i=0; i<strs.length; i++) {
        let str = strs[i].trim();

        mytopic.data += str + "\n"; //add to current topic data.
        subtopic.data += str + "\n"; //add to current subtopic data.

        if (!defstring.includes(str.charAt(0))) {
            //if the first character is not a definition, then it is a comment.  
            //add to the current topic.  

            continue;
        }
        //search from longest key first.  
        keyfind: for (let j=defmap.length-1; j>=0; j--) {
            for (const [key, val] of Object.entries(defmap[j])) {
                if (str.startsWith(key)) {
                    let type = val;
//                    if (type === "TOPIC") {
                    topicstart[key].push(i);
                    if (key === "**") {
                        let ttop = str.slice(2).trim();
                        if (ttop.indexOf(':') !== -1) {
                            ttop = ttop.split(':')[0].trim();
                        }
                        currenttopic = ttop;


                        break keyfind;
                    }
    /*
    var defmap = [{"#": "REF",">": "CMD", "-": "SUBTASK"}, 
        {"##": "REF2", "**": "TOPIC", "@@": "QUESTION", "--": "NOTE", "==": "ANSWER", "$$": "ENV", "!!": "ERROR"}, 
        {"-->": "ENDCOMMENT"}, 
        {"<!--": "STARTCOMMENT"}];
    */
                    //allow for --notes.  
                    else if (key.length < 3 && key !== "**"){


                        //adjust sortorder based on order of occurrence for now. 

                        break keyfind;
                    }

                }
            }


        }

    }

    //iterate through to populate topic trees.  
    //make 0 the most recent entry.  
    //reverse through file.  
    for (let i=topicstart['**'].length-1; i>-1; i--) {
        let startline = strs[topicstart['**'][i] ];
        tkey = startline.slice(2).trim(); //get the topic key from the line.
        initArray(tkey, topicarray); //if doesnt exist, add.  
        let myorder = 0;
        myorder = topicarray[tkey]?.length || 0; //get the current order of the topic.
        mytopic = {"file": filePath, "_": "**", "**": tkey, "..": unixTimestamp, ":": topicstart['**'][i], "line": topicstart['**'][i], "topic": tkey, "sortorder": myorder, "date": mydate, "data": ""};
        mytopic.data = strs.slice(topicstart['**'][i], (i+1)<topicstart['**'].length?topicstart['**'][i+1]:strs.length).join("\n"); //get the topic data from the lines.

        //add to vectra (vector DB) this data for later similarity search?  
        //complete index as well as topic based index.  


        //check if exists already.  
        const found = topicarray[tkey]?.find(element => element.file === mytopic.file && element.line === mytopic.line);
        if (found === undefined) {
            topicarray[tkey]?.push(mytopic); //add the previous topic to the array.
            addVectorData(mytopic); //add the topic to the vector DB.
            if (bookname !== "") {
                mytopic.topic = bookname;
                addVectorData(mytopic); //add the book topic to the vector DB.
                mytopic.topic = currenttopic; //restore the original topic for the current topic.
            }
        }

        //adjust sortorder based on order of occurrence for now. 

        currenttopic = tkey;
    }
    let topicidx = 0;
    if (topicstart['**'].length > 0) {
        //set first topic to last entry in file.  
        currenttopic = strs[topicstart['**'][topicidx++] ].slice(2).trim(); //set the current topic to the first topic found.
    }

    //add the date to the topic start array in case we 
    // have some lines without topic.

    //some confusion from starting at end of array.  
    //desire is to put most recent at [0] index.
    for (const [key, val] of Object.entries(topicstart)) {
        topicidx = topicstart["**"].length - 1; //reset topic index for each key.
        for (let i=topicstart[key].length-1; i>-1; i--) {
            let startline = strs[topicstart[key][i] ];

            //get current topic from line number.  
            while (topicstart[key][i] < topicstart["**"][topicidx] && topicidx > -1) {
                topicidx--; //increment topic index until we find a topic that is after the startline.
            }
            if (topicidx === -1) {
                //no more topics, use date as topic.
                currenttopic = mydate.toString(); //set the current topic to the date.
            }
            else{
                currenttopic = strs[topicstart["**"][topicidx] ].slice(2).trim(); //set the current topic to the next topic found.
            }
            //end get the current topic from the line number.

            let ckey = startline.slice(key.length).trim();
            let myorder = 0;
            myorder = arrays[key][ckey]?.length || 0; //get the current order of the topic.
            

            subtopic = {"file": filePath, "_": key, "..": unixTimestamp, ":": topicstart[key][i], "**": currenttopic, "line": topicstart[key][i], "topic": currenttopic, "sortorder": myorder, "date": mydate, "data": ""};
            //for now just get two lines of data for subtopics.
            subtopic.data = strs.slice(topicstart[key][i],topicstart[key][i]+2 ).join("\n"); //get the subtopic data from the lines.
            initArray(ckey, arrays[key]); //if doesnt exist, add.  

            const found = arrays[key][ckey]?.find(element => element.file === subtopic.file && element.line === subtopic.line);
            if (found === undefined) {
                arrays[key][ckey]?.push(subtopic); //add the previous topic to the array.
            }
        }
    }
    initArray(currenttopic, topicarray); //if doesnt exist, add.  

    const found = topicarray[currenttopic]?.find(element => element.file === mytopic.file && element.line === mytopic.line);
    if (found === undefined) {
        topicarray[currenttopic]?.push(mytopic); //add the previous topic to the array.
        addVectorData(mytopic); //add the topic to the vector DB.
        if (bookname !== "") {
            mytopic.topic = bookname;
            addVectorData(mytopic); //add the book topic to the vector DB.
            mytopic.topic = currenttopic; //restore the original topic for the current topic.   
        }
    }
//do we want this?  
    if (!reload){
        topicarray[mydate.toString()]?.push(mypage);       
    }
    return mydate;
}

export function getBooksPath(): string{
    const mySettings = vscode.workspace.getConfiguration('mrrubato');	
    let booksFolder = mySettings.booksFolder;
    return booksFolder;
}

export function getBookPath() : string{
    const mySettings = vscode.workspace.getConfiguration('mrrubato');	
    let bookFolder = mySettings.bookfolder;
    return bookFolder;
}

export function getBookVectorPath() : string{
    const mySettings = vscode.workspace.getConfiguration('mrrubato');	
    let bookvectorFolder = mySettings.bookvectorfolder;
    return bookvectorFolder;
}


export function getGenBookPath() : string{
    const mySettings = vscode.workspace.getConfiguration('mrrubato');	
    let genbookFolder = mySettings.genbookfolder;
    return genbookFolder;
}

export function getUri(path: string) : vscode.Uri {
    if (!vscode.workspace.workspaceFolders) {
        return vscode.Uri.parse("");
    }
    const folderUri = workspaceUri;
//    const retUri = folderUri.with({ path: posix.join(folderUri.path, path) });
    const retUri = folderUri.with({ path: posix.join(folderUri.path, path) });
    return retUri;
}


function getGenBookUri() : vscode.Uri {
    if (!vscode.workspace.workspaceFolders) {
        return vscode.Uri.parse("");
    }
    const folderUri = workspaceUri;
    const genBookFolder = getGenBookPath();
    const genBookUri = folderUri.with({ path: posix.join(folderUri.path, genBookFolder) });
    return genBookUri;
}

function getBookUri() : vscode.Uri {
    if (!vscode.workspace.workspaceFolders) {
        return vscode.Uri.parse("");
    }
    // this should be a book path.  Use as you would work on the project.  
    const folderUri = workspaceUri;

    const bookFolder = getBookPath(); //get the book folder from settings.
    const bookvectorFolder = getBookVectorPath(); //get the book vector folder from settings.
    const bookUri = folderUri.with({ path: posix.join(folderUri.path, bookFolder) });
    return bookUri;
}


async function copyGenPage(genPage: string) {
    //get file content of the current genpage.
    const currentGenpageUri = getUri(genPage);
    console.log(`Current genpage URI: ${currentGenpageUri.fsPath}`);
    let length = 0;
    try{
        const currentContent = await vscode.workspace.fs.readFile(currentGenpageUri);        
        length = currentContent.length;
    } catch (err){
        console.log(`Error reading current genpage: ${err}`);
    }
    console.log(`Current genpage content length: ${length}`);
    if (length === 0) {
        console.log(`Copying most recent Genbook to: ${genPage}`);

        //current genpage is empty, we may want to insert data from the previous genpage.
        //insert data into genpage from previous genpage..
        let folder = genPage.split('/').slice(0, -1).join('/'); //get the folder path of genpage.
        //find previous page
        //list directory

        const genpageFiles = await readFileNamesInFolder(folder + "/", false); //list files in the genpage folder.
        //get latest..
        console.log(`copying Genpage content from latest file to current genpage dir ${genpageFiles.length} files`);
        let latestGenpage = genpageFiles.sort((a, b) => a.localeCompare(b)).pop(); //get the latest file based on modification time.
        console.log(`Latest genpage file: ${latestGenpage}`);
        if (latestGenpage) {
            console.log(`Copying content from latest genpage: ${latestGenpage} to current genpage: ${genPage}`);
            //copy content from the latest genpage to the current genpage.
            const latestGenpageUri = getUri(latestGenpage);
            const currentGenpageUri = getUri(genPage);
            const latestContent = await vscode.workspace.fs.readFile(latestGenpageUri);
            console.log(`Read content from latest genpage: ${latestContent.length} bytes`);
            //truncate to only use latest N lines of content..
            const latestContentStr = Buffer.from(latestContent).toString('utf8');
            const latestContentLines = latestContentStr.split('\n');
            const N = 20; // number of lines to keep, for now, lets keep it minimal.  
            //dont make this repeated context, we want run commands to be distinguishable, not sure what to bring if anything..

            const truncatedContent = latestContentLines.slice(-N).join('\n');
            const latestContentBuffer = Buffer.from(truncatedContent, 'utf8');
            console.log(`Writing truncated content to current genpage: ${truncatedContent.length} to ${genPage}`);
            await vscode.workspace.fs.writeFile(currentGenpageUri, latestContentBuffer);

        }
    }

}

function loadBook(context: vscode.ExtensionContext | null = null) {

    if (!vscode.workspace.workspaceFolders) {
        return vscode.window.showInformationMessage('No folder or workspace opened');
    }
    //read all files in /book folder and parse them.  
 
    const bookUri = getBookUri(); //get the book uri.
    const fileUri = bookUri.with({ path: posix.join(bookUri.path, '/definitions.txt') });

    topicarray = {};   //reset topic array.
    arrays = {}; //reset definition arrays.  
    for (let i=0; i<defmap.length; i++) {
        for (const [key, val] of Object.entries(defmap[i])) {   
            arrays[key] = {}; //initialize the array for each key.  
        }
    }

    readFilesInFolder(bookUri).then(async (result) => {
        console.log(`Total size: ${result.total} bytes, File count: ${result.count}`);
        console.log(topicarray);
        //add this to our CompletionItemProvider.   
        sortRecency();
        console.log(`Sorted topic array: ${Object.keys(topicarray).length} elements`);

//        select(result.genpage, BOOK_OPEN_FILE); //select and open genbook topic
        let genPage = result.genpage + ".txt";

        await copyGenPage(genPage); //copy content from previous genpage if needed.


        
        
        let YYYYmmdd = result.page.split('/').at(-1); //get the date from the path.

                //open the most recent file.
        select(YYYYmmdd, BOOK_OPEN_FILE); //select and open most recent date..
        console.log(`Opened most recent topic file: ${result.page}.txt`);

        let currentdate = createDateFromYYYYmmdd(YYYYmmdd); //get the current date in YYYYMMDD format.
        let prevdate = new Date(currentdate);
        prevdate.setFullYear(currentdate.getFullYear() - 1); //get the date one year ago.
        
        //see if this logic works.  OK we have a small relationship graph.  
        console.log(`Building topic graph from ${prevdate.toISOString().slice(0,10).replace(/-/g,"")} to ${currentdate.toISOString().slice(0,10).replace(/-/g,"")}`);
        buildTopicGraph(prevdate.toISOString().slice(0,10).replace(/-/g,""), currentdate.toISOString().slice(0,10).replace(/-/g,"")); //build the topic graph for last year.  
        console.log(bookgraph);

        //start workers.  
        if (context){
            Worker.initWorkers(context); //start the workers.
        }

    
    });


    function createDateFromYYYYmmdd(dateString) {
        try{
            const year = parseInt(dateString.substring(0, 4));
            const month = parseInt(dateString.substring(4, 6)) - 1; // Month is 0-indexed
            const day = parseInt(dateString.substring(6, 8));
            return new Date(year, month, day);
        } catch (error) {
            console.error(`Error parsing date: ${error}`);
            return new Date(); // Return null or handle the error as needed
        }
      }
}

