import { renderPrompt } from '@vscode/prompt-tsx';
import * as vscode from 'vscode';
import * as Book from './book';
import * as fs from 'fs';
import * as transcriber from './transcriber';
import { ToolCallRound, ToolResultMetadata, ToolUserPrompt } from './toolsPrompt';
import * as cp from 'child_process';
import * as TerminalWorker from './terminalworker';

//import mmap from '@riaskov/mmap-io';

let myStatusBarItem: vscode.StatusBarItem;

export let recentTabs = [];

let prevCompletions = [];
let prevk = '';
import * as midiin from './midi/midi-in';
import * as tree from './midi/tree';
import { currenttopic } from './book';
import path, { posix, basename } from 'path';

//import midiin from './midi/midi-in.js';
//import tree from './midi/tree.js';
//
//const midiin = require('./midi/midi-in');
//const tree = require('./midi/tree');


export interface TsxToolUserMetadata {
    toolCallsMetadata: ToolCallsMetadata;
}

export interface ToolCallsMetadata {
    toolCallRounds: ToolCallRound[];
    toolCallResults: Record<string, vscode.LanguageModelToolResult>;
}

export function isTsxToolUserMetadata(obj: unknown): obj is TsxToolUserMetadata {
    // If you change the metadata format, you would have to make this stricter or handle old objects in old ChatRequest metadata
    return !!obj &&
        !!(obj as TsxToolUserMetadata).toolCallsMetadata &&
        Array.isArray((obj as TsxToolUserMetadata).toolCallsMetadata.toolCallRounds);
}

function positionToString(pos: vscode.Position): string {
    return `[${pos.line},${pos.character}]`;
}

function editorRanges(prefix: string, editor: vscode.TextEditor | undefined) {
    if (editor === undefined) { return; }
    if (editor.visibleRanges.length === 1) {
        let visibleRange = editor.visibleRanges[0];
//        console.log(`${prefix} visible ${positionToString(visibleRange.start)} ${positionToString(visibleRange.end)}  selectionStart ${positionToString(editor.selection.start)} selectionEnd ${positionToString(editor.selection.end)}`);
        editor.document.getText(visibleRange).split('\n').forEach((line, index) => {
//            console.log(`line ${index + visibleRange.start.line}: ${line}`);
            //add this to context.  
        });
    }
};

export function registerStatusBarTool(context: vscode.ExtensionContext) {
	const myCommandId = 'sample.showSelectionCount';
	context.subscriptions.push(vscode.commands.registerCommand(myCommandId, () => {
		const n = getNumberOfSelectedLines(vscode.window.activeTextEditor);
		vscode.window.showInformationMessage(`Yeah, ${n} line(s) selected... Keep going!`);
	}));

	// create a new status bar item that we can now manage
	myStatusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
	myStatusBarItem.command = myCommandId;
	context.subscriptions.push(myStatusBarItem);

	// register some listener that make sure the status bar 
	// item always up-to-date
	context.subscriptions.push(vscode.window.onDidChangeTextEditorSelection(changeEvent => { 
        updateStatusBarItem(); 
    }));


//    vscode.window.onDidChangeTextEditorSelection( changeEvent => { editorRanges('selection changed: ', changeEvent.textEditor); }, null, context.subscriptions);
//    vscode.window.onDidChangeTextEditorVisibleRanges( changeEvent => { editorRanges('visible ranges changed: ', changeEvent.textEditor); }, null, context.subscriptions);

	// update status bar item once at start
	updateStatusBarItem();
}

export function updateStatusBarItem() {

    editorRanges('updateStatusBarItem: ', vscode.window.activeTextEditor);
	const n = getNumberOfSelectedLines(vscode.window.activeTextEditor);

	if (n > 0) {
		myStatusBarItem.text = `$(megaphone) ${n} line(s) selected`;
		myStatusBarItem.show();
	} else {
		myStatusBarItem.hide();
	}
}

function getNumberOfSelectedLines(editor: vscode.TextEditor | undefined): number {
	let lines = 0;
	if (editor) {
		lines = editor.selections.reduce((prev, curr) => prev + (curr.end.line - curr.start.line), 0);
	}
	return lines;
}

export function registerCompletionTool(context: vscode.ExtensionContext){

    //need multiple providers for "*", "#", ">", "@", "="
    //# -> refs
    //> -> commands
    //@ -> users
    //@@ -> questions
    //== -> answers


    const provider2 = vscode.languages.registerCompletionItemProvider(
        'plaintext',
        {
            provideCompletionItems(document: vscode.TextDocument, position: vscode.Position) {

                // get all text until the `position` and check if it reads `console.`
                // and if so then complete if `log`, `warn`, and `error`
                let myarray = [];


                let linePrefix = document.lineAt(position).text.slice(0, position.character);
                if (position.character === 0) {
                    //new line, get previous line.  
                    //if topic, then logCommand.  
                    //not a good idea to do this here.  
                    /*
                    linePrefix = document.lineAt(position.line-1).text;
                    if (linePrefix.startsWith('**')) {
                        //if it is a topic, then logCommand.  
                        Book.addToHistory(linePrefix.substring(2));
                        Book.logCommand(linePrefix);
                    }
                    */
                }
                if (linePrefix.endsWith('**')) {

                    console.log(Book.topicarray);
                    myarray = Book.findTopicsCompletion("");
                    return myarray;
                }

                keyfind: for (let j=Book.defmap.length-1; j>=0; j--) {
                    for (const [k, v] of Object.entries(Book.defmap[j])) {
                        //for now excluding the '-' key.
                        if (linePrefix.endsWith(k)) {
                            if (k.length ===1 && !linePrefix.startsWith(k)) {
                                //cant do autocomplete for single characters.  
                                //only from two characters to prevent overautocomplete.  
                                continue;
                            }
                            else{
                                for (const [key, value] of Object.entries(Book.arrays[k])) {

                                    if (value !== undefined && value.length > 0) {

                                        let ci = new vscode.CompletionItem(key, vscode.CompletionItemKind.Text);
                                        ci.detail = `${k}: ${key}`;
                                        let doc = "";
                                        let sortText = "0000";
                                        for (let item of value) {
            
                                            //set sortText to top if it is in selection history.  
                                            const found = Book.selectionhistory['**']?.findIndex((t) => t === item.topic) ?? -1;
                                            if (found > -1){
                                                sortText = (Book.MAX_SELECTION_HISTORY-found).toString(10).padStart(4, '0').toUpperCase();
                                                item.sortorder = Book.MAX_SELECTION_HISTORY-found;
                                            }
                                            doc += Book.itemToDoc(item);
            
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
                                prevCompletions = [...myarray];
                                prevk = k;
//                                console.log('Sorted myarray:', myarray);

                                return myarray;
                            }
                        }
                    }
                }
                if (linePrefix.endsWith('>') && linePrefix.startsWith('>')) {
                    console.log(Book.arrays['>']);
                    for (const [key, value] of Object.entries(Book.arrays['>'])) {
                        if (value !== undefined && value.length > 0) {

                            let ci = new vscode.CompletionItem(key, vscode.CompletionItemKind.Text);
                            ci.detail = `Command: ${key}`;
                            let doc = "";
                            let sortText = "0000";
                            for (let item of value) {

                                //set sortText to top if it is in selection history.  
                                const found = Book.selectionhistory['**']?.findIndex((t) => t === item.topic) ?? -1;
                                if (found > -1){
                                    sortText = (Book.MAX_SELECTION_HISTORY-found).toString(10).padStart(4, '0').toUpperCase();
                                    item.sortorder = Book.MAX_SELECTION_HISTORY-found;
                                }
                                doc += Book.itemToDoc(item);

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
                    prevCompletions = [...myarray];
                    return myarray;

                }
                if (linePrefix.endsWith('/')){
                    //include all topics with this.  


                    //need sorted keys.  
//                    console.log(Book.topicarray);
                    //allow to trigger even if we have already completed.  
                    if (linePrefix.startsWith('**')){

                    }
                    else if (linePrefix.substring(linePrefix.lastIndexOf(' ')+1).startsWith('**')){
                        //adjust linePrefix to be just the topic.
                        linePrefix = linePrefix.substring(linePrefix.lastIndexOf(' ')+1);
                    }
                    if (linePrefix.startsWith('**')){
                        let myarray = Book.findTopicsCompletion(linePrefix);
                            //use Book.alltopics to get sorted array.  
                        return myarray;
                    }
                    else{
                        //find all in prevCompletions that fits..
                        /*
                        export var defmap = [{"#": "REF",">": "CMD", "-": "SUBTASK", "@": "USER", ";": "COMMENT"}, 
                            {"##": "REF2", "~~": "SUGGESTION", "**": "TOPIC", "@@": "QUESTION", "->": "DGRAPH", 
                                "::": "SUMMARY", "&&": "CONTEXT", 
                                "--": "NOTE", "==": "ANSWER", "$$": "ENV", "!!": "ERROR", "%%": "WORKER"}, 
                            {"-->": "ENDCOMMENT", "!--": "ERRORNOTE" }, 
                            {"<!--": "STARTCOMMENT"}];
                        */
                        if (prevk === '>') { //special handling for ignoring command prefix name
                            linePrefix = linePrefix.substring(linePrefix.indexOf(' ')+1);
                        }
                        else{
                            linePrefix = linePrefix.substring(prevk.length); //remove '**' for topic search
                        }
                        prevCompletions = prevCompletions.filter(ci => ci.label.includes(linePrefix));
                        return prevCompletions;
                    }

                }
                else{
                    /*
                    for (const [key, value] of Object.entries(Book.topicarray)) {
                        if (value !== undefined && value.length > 0) {
                            let ci = new vscode.CompletionItem(key, vscode.CompletionItemKind.Text);
                            ci.detail = `Topic: ${key}`;
                            let doc = "";
                            for (let item of value) {
                                doc += `File: ${item.file}, Line: ${item.line}, Sort: ${value[0].sortorder}\n`;
                                doc += `Link: [${item.file}](${item.file}#L${item.line})\n`;
                            }
                            ci.documentation = new vscode.MarkdownString(`${doc}`);
                            ci.sortText = value[0].sortorder.toString(16).padStart(4, '0').toUpperCase();
                            myarray.push(ci);
                        }                    
                    }
                    */
                    return myarray;
                }
            }
        },
        '*', //trigger single character
        '>',
        '/', //trigger on '/'
        '#', 
        '@',
        '!', 
        '-', 
        '$', 
//        '\n', //trigger on newline
        //not sure this is a good idea.  Seems to work ok.  


        //switch from '.' to '**' to trigger on '**' instead 
    );
    //add custom completions to the extension 
    context.subscriptions.push(provider2);
}





function getWorkspaceTestPatterns() {
	if (!vscode.workspace.workspaceFolders) {
		return [];
	}

    let bookPath = Book.getBookPath();
	return vscode.workspace.workspaceFolders.map(workspaceFolder => ({
		workspaceFolder,
		pattern: new vscode.RelativePattern(workspaceFolder.uri.path + "/" + bookPath, '**/*.txt'),
	}));
}


//this may reload unnecessarily.  
export function startWatchingWorkspace(context: vscode.ExtensionContext) {
	return context.subscriptions.push(...getWorkspaceTestPatterns().map(({ pattern }) => {
		const watcher = vscode.workspace.createFileSystemWatcher(pattern);

		watcher.onDidCreate(fileUri => {
            vscode.workspace.openTextDocument(fileUri).then((document) => {
                let text = document.getText();
                console.log(`${fileUri.path} ... read`);
                // parse this.  
                Book.loadPage(text, fileUri.path);
            });

		});
		watcher.onDidChange(async fileUri => {
            vscode.workspace.openTextDocument(fileUri).then((document) => {
                let text = document.getText();
                console.log(`${fileUri.path} ... read`);
                // parse this.  
                Book.loadPage(text, fileUri.path, 0, "", true); //set reload flag so we dont get too much mess..
            });

		});



		return watcher;
	}));
}


export function stopWatchingMMAP(name: string){
    let basePath = "temp/";
    fs.unwatchFile(basePath + name);
}


//use for monitoring topic state changes when selecting times and filters..
export function startWatchingMMAP(name: string){
    //watch the mmap file for changes and update the book accordingly.
    let basePath = "temp/";

    //read initial if exists..
    if (fs.existsSync(basePath + name)) {
        const file = fs.openSync(basePath + name, 'r');
        const stats = fs.fstatSync(file);
        const data = Buffer.alloc(stats.size);
        fs.readSync(file, data, 0, stats.size, 0);
        const content = data.toString();
        console.log(`Initial read of MMAP file ${name}, size: ${stats.size}`);
        // Book.loadPage(content, "mmap:" + name);
    }

    fs.watchFile(basePath + name, { interval: 3000 }, (curr, prev) => {
        if (curr.mtimeMs !== prev.mtimeMs) {
            const file = fs.openSync(basePath + name, 'r+');
            const data = Buffer.alloc(curr.size);
            fs.readSync(file, data, 0, curr.size, 0);
            const content = data.toString();

//            const newBuf = mmap.map(curr.size, mmap.MAP_SHARED, file, 0);
            // Process the new data in newBuf
            console.log(`MMAP file ${name} changed, new size: ${curr.size}`);
            // For example, you could parse the new data and update the book accordingly
            // Book.loadPage(newBuf.toString(), "mmap:" + name);
        }
    });


}


var transcriberTopic = "";
var lasturl = "";
var lastdate = 0;
var transcriberTopics = {}; //populate latest topic for each language.  Reduce repetition

export function getSelectionInfo(editor: vscode.TextEditor | undefined): string {

    let selectionInfo = "";

    if (editor) {
        let filePath = editor.document.uri.fsPath;


        const folderUri = vscode.workspace.workspaceFolders[0].uri;
        let fname = editor.document.uri.fsPath.replace(folderUri.path + "/", ""); //remove the folder path from the file name for display purposes.
        const selection = editor.selection;
        if (!selection.isEmpty) {
            selectionInfo = `**${fname}:${selection.start.line}\n`;
            selectionInfo += `$$(=${selection.start.line}\n`;
            selectionInfo += `$$)=${selection.end.line}\n`;

        }
        else{
            selectionInfo = `**${fname}:${selection.start.line}\n`;
        }
    }
    return selectionInfo;
}

export function writeToTranscriber(lang: string, topic: string = "", data : string = "",transcriptFolder: string = "C:/devinpiano/transcripts/", booksFolder="C:/devinpiano/books/"){
    let now = Book.formatDate();
    const mySettings = vscode.workspace.getConfiguration('mrrubato');	
    transcriptFolder = mySettings.get('transcriptfolder', transcriptFolder);
    let fname = `${transcriptFolder}${lang}/${now}.txt`;

    if (!fs.existsSync(fname)) {
        //create the file if it doesn't exist.  
        try {
            fs.mkdirSync(`${transcriptFolder}${lang}`, { recursive: true });
            fs.writeFileSync(fname, "");  //dont think we need this..
        } catch (err) {
            console.error(`Error creating transcriber file ${fname}:`, err);
        }
    }
    if (topic === ""){
        topic = Book.currenttopic;
    }
    console.log(`Writing to transcriber file ${fname} with topic ${topic} and data ${data}`);
    if (!(lang in transcriberTopics) || transcriberTopics[lang] !== topic){
        //if topic has changed, add to file.  
        fs.appendFileSync(fname, `**${topic}\n`); //append topic to file.
        transcriberTopics[lang] = topic;
    }

    
    fs.appendFileSync(fname, `${data}\n`); //append command to topic.

    //if this folder exists in books..
    booksFolder = mySettings.get('booksfolder', booksFolder);
    let bfname = `${booksFolder}${lang}`;
    /*
    if (!fs.existsSync(bfname)) {
        //create the file if it doesn't exist.  
        fs.mkdirSync(`${booksFolder}${lang}`, { recursive: true });
        fs.writeFileSync(bfname, "");
    }
    */
   if (fs.existsSync(bfname)) {
        bfname = bfname + `/${now}.txt`;
       fs.appendFileSync(bfname, `${data}\n`); //append command to book.
   }

//    if (fs.existsSync())
}


export function readFromTranscriber(str: string, lang: string, now: string = Book.formatDate(), transcriptFolder: string = "C:/devinpiano/transcripts/"){

    const mySettings = vscode.workspace.getConfiguration('mrrubato');	
    transcriptFolder = mySettings.get('transcriptfolder', transcriptFolder);
    let fname = `${transcriptFolder}${lang}/${now}.txt`;

    fs.readFile(fname, 'utf8', (err, data) => {
        if (err) {
            console.error(`Error reading file ${fname}:`, err);
        }
        else{
            console.log(`File ${fname} read successfully.`);
            if (str.startsWith('$$')){
                //time reference already..
                writeToTranscriber(lang, 'REF', str);
            }
            else{
                //find timestamp associated and communicate..
                let topics = transcriber.transcribe(data, now); //use date as initial topic.);
                for (let t of topics){
                    for (let cmd of t.cmds){

                        if (cmd.vars['ORIGINAL'].slice(0, str.length) === str && cmd.cmd === "Record Feedback"){
                            console.log("Found matching feedback command: ", cmd);
                            //open URL to location...
                            writeToTranscriber(lang, t.topic, `$$${cmd.vars['TIME']}\n`);
                            return true;

                        }
                    }
                }
            }
        }
    });

    return false;
}

function getContextFromCommand(cmd: any): string {
    let context = '';
    if (lasturl !== cmd.vars['URL'] || Math.random() < 0.1){ //remind of URL sometimes.. going to have to find prev URL in link command..
        if (cmd.vars && cmd.vars['ALIAS']) {
            context = cmd.vars['ALIAS'] + '|';
        }
        if (cmd.vars && cmd.vars['URL']) {
            context += cmd.vars['URL'];
            console.log(`Context URL: ${context}`);
            lasturl = cmd.vars['URL'];
        }
    }

    if (cmd.vars && cmd.vars[')']){
        context += ":" + cmd.vars[')'];
    }
    if (cmd.vars && cmd.vars['&&']){
        context += "\n-" + cmd.vars['&&'];
    }
    return context;
}
export function startWatchingTranscriber(lang: string, transcriptFolder: string = "C:/devinpiano/transcripts/"){


    //watch the transcriber folder for changes and update the book accordingly.
    //get fname as YYYYMMDD.txt
    let now = Book.formatDate();
    const mySettings = vscode.workspace.getConfiguration('mrrubato');	
    transcriptFolder = mySettings.get('transcriptfolder', transcriptFolder);
    let fname = `${transcriptFolder}${lang}/${now}.txt`;
    let lasttopic = "";
    if (!fs.existsSync(fname)) {
        //create the file if it doesn't exist.  
        fs.writeFileSync(fname, "");
    }
    fs.readFile(fname, 'utf8', (err, data) => {
        if (err) {
            console.error(`Error reading file ${fname}:`, err);
        }
        else{
            console.log(`File ${fname} read successfully.`);
            let topics = transcriber.transcribe(data, now); //use date as initial topic.);
            if (topics.length > 0){
                let topic = topics[topics.length-1].topic;
                Book.addToHistory(topic);
                lasttopic = topic;
                transcriberTopics[lang] = topic;

            }

        }
    });

    //is default 5000 ms ok
    fs.watchFile(fname, { interval: 5000 }, (curr, prev) => {
        if (curr.size !== prev.size && curr.size > prev.size) {
            const stream = fs.createReadStream(fname, { start: prev.size, end: curr.size });
            let incomingData = '';
            stream.on('data', (chunk) => {
                incomingData += chunk.toString();
                console.log(`Received chunk of data: ${chunk.toString()}`);
            });

            stream.on('error', (error) => {
                console.error('Error reading stream:', error);
            });
            
            stream.on('end', () => {
                console.log('Finished reading stream.');
                let topics = transcriber.transcribe(incomingData, Book.selectedtopic); //use selected topic to start..
                console.log("Transcribed topics:", topics);
                let today = new Date();
                let todaydate = today.getFullYear()*10000 + (today.getMonth()+1)*100 + today.getDate();
                if (todaydate !== lastdate){
                    lasturl = ""; //reset URL so we get context for new day file..

                }
                lastdate = todaydate;
                let file = todaydate + ".txt";
                if (topics.length > 0){
                    //read commands and do something..
                    let topic = topics[topics.length-1];
                    console.log("Processing topics:", topics.length, "last topic:", lasttopic);
                    for (let t of topics){
                        //open topic if not already open..
                        console.log("Current topic:", Book.selectedtopic);
                        //lasttopic == "" should be start of day book..
                        if ((t.topic !== Book.selectedtopic && t.topic !== lasttopic) || lasttopic === ""){
                            console.log("Adding to history and selecting topic ", t.topic);
//                        if (t.topic !== lasttopic){
                            //topic has changed, do something if needed
                            //only add to history if topic has changed.  
                            console.log("Topic has changed, updating page and selecting new topic:", t.topic);
                            Book.updatePage(Book.getBookPath() + "/" + file, '**' + t.topic + '\n', -1, -1); //append to end of file.
                            
//                            Book.addToHistory(t.topic); //this happens in select..
                            lasttopic = t.topic;
                            Book.select(t.topic);
                            vscode.commands.executeCommand('workbench.action.chat.open', "@mr /read " + "**" + t.topic );

                        }
                        /*
                        for (let l of t.data.split('\n')){
                            if (l.startsWith("Pause")){
                                vscode.commands.executeCommand('workbench.action.chat.open', "@mr /stop");
                            }

                        }
                        */
                        for (let cmd of t.cmds){
                            console.log("Processing command: ", cmd);
                            //for now just log the command.  In the future we can do something with it.
                            if (cmd.cmd === "Pause"){
                                vscode.commands.executeCommand('workbench.action.chat.open', "@mr /stop");
                            }
                            if (cmd.cmd === "Restart"){

                                vscode.commands.executeCommand('workbench.action.restartExtensionHost');
//                                vscode.commands.executeCommand('workbench.action.chat.open', "@mr /restart");
                            }
                            let _ = "hotkeys";
                            let top = Book.currenttopic;
                            let booktop = "";
                            let bookpath = Book.getBookPath() + "/" + file;
                            if (cmd.vars && cmd.vars['_']){
                                _ = cmd.vars['_'];
                            }
                            if (cmd.vars && cmd.vars['**']){
                                top = cmd.vars['**'];
                            }
                            if (cmd.vars && cmd.vars['***']){
                                booktop = "**"  + cmd.vars['***'];
                            }

                            if (cmd.cmd === "Ask"){
                                let input = "";
                                let output = "";
                                let context = "";
                                context = getContextFromCommand(cmd);
                                if (cmd.vars && cmd.vars['QUERY']){
                                    input = cmd.vars['QUERY'] + '\n';
                                }
                                if (cmd.vars && cmd.vars['ANSWER']){
                                    output = cmd.vars['ANSWER'] + '\n';
                                    output = output.replace(/\t/g, '\n');
                                }

                                if (_ === "hotkeys"){
                                    Book.updatePage(bookpath, "#" + context + "\n@@" + input + "\n==\n" + output + "\n$$\n", -1, -1); //append to end of file.
                                }
                                else{
                                    //simply query the model with the input.. maybe do this anyway..
                                    //do I need this?  this will go to genbook..
//                                    Book.updatePage(Book.getBookPath() + "/" + file, "**" + top + "\n@@" + input + "\n", -1, -1); //append to end of file.
                                    vscode.commands.executeCommand('workbench.action.chat.open', "@mr /chat " + "**" + top + "\n" + booktop + "\n@@" + input);

                                }
                            }

                            if (cmd.cmd === "Generate"){
                                if (_ === "book"){
                                    console.log("Generate command received for book");
                                    //need to update this function call..
                                    //page, text, linefrom, lineto, show, save
                                    Book.updatePage(bookpath, '^^&\n', -1, -1, true, true); //append to end of file?
                                    //just to indicate that we have generated something..
                                    let [topkey, topicdata] = Book.pickTopic([top]); //get the topic from the topicarray.
                                    let tempfile = "/temp/" + top;
                                    fs.writeFileSync(tempfile, topicdata);
                                    let prompt = `Use this source file @${top} and this context @${tempfile} and only change content and only append to @${bookpath}`;
                                    //for now just use PI identifier..
                                    let cmd = `>$PI pi \"${prompt}\"`;
                                    console.log("Executing command: " + cmd);
                                    //vscode.commands.executeCommand('mrrubato.mytutor.runAgent', cmd);
                                    TerminalWorker.run(cmd); //will this work ok?  
                                    //dont actually need return value..
                                    //>$1 pi "make a graph in @generate/music3.py to represent the statistics created"


                                }
                                else if (_ === "git"){

                                }

                            }
                            if (cmd.cmd === "Regenerate") {
                                if (_ === "book"){

                                }
                                else if (_ === "git"){
                                    
                                }

                            }
                            if (cmd.cmd === "Accept"){
                                if (_ === "book"){

                                }
                                else if (_ === "git"){
                                    
                                }

                            }
                            if (cmd.cmd === "Reject"){
                                if (_ === "book"){

                                }
                                else if (_ === "git"){

                                }

                            }

                            if (cmd.cmd === "Comment"){
                                let input = "";
                                let t = "";
                                let context = getContextFromCommand(cmd);
                                if (cmd.vars && cmd.vars['COMMENT']){
                                    input = cmd.vars['COMMENT'] + '\n';
                                }
                                if (cmd.vars && cmd.vars['TIME']){
                                    t = "$$" + cmd.vars['TIME'] + '\n';
                                }
                                Book.updatePage(Book.getBookPath() + "/" + file, t + context + input, -1, -1); //append to end of file.
                            }
                            if (cmd.cmd === "Record Feedback"){
                                //do something with the feedback.  For now just log it.
                                let context = getContextFromCommand(cmd);
                                let input = "";
                                let t = "";
                                if (cmd.vars && cmd.vars['FEEDBACK']){
                                    input = cmd.vars['FEEDBACK'] + '\n';
                                }
                                if (cmd.vars && cmd.vars['ORIGINAL']){
                                    input = cmd.vars['ORIGINAL'] + "\n";
                                }
                                //add data to file..

                                if (cmd.vars && cmd.vars['TIME']){
                                    t = "$$" + cmd.vars['TIME'] + '\n';
                                }
                                //get todays date for filename.  

                                Book.updatePage(Book.getBookPath() + "/" + file, t + "#" + context + "\n" + input, -1, -1); //append to end of file.

                            }
                            if (cmd.cmd === "Time Jump" || cmd.cmd === "Time Zoom"){
                                //see what time is set and adjust topic selection accordingly..
                                let t = Date.now()/1000;
                                if (cmd.vars && cmd.vars['TIME']){
                                    t = parseFloat(cmd.vars['TIME']);
                                }
                                let w = 86400; // default 1 day
                                if (cmd.vars && cmd.vars['WINDOW']){
                                    w = parseFloat(cmd.vars['WINDOW']);
                                }
                                let s = t - w/2;
                                if (cmd.vars && cmd.vars['START']){
                                    s = parseFloat(cmd.vars['START']);
                                }
                                let e = t + w/2;
                                if (cmd.vars && cmd.vars['END']){
                                    e = parseFloat(cmd.vars['END']);
                                }
                                console.log(`Time Jump/Zoom to ${new Date(s*1000).toISOString()} - ${new Date(e*1000).toISOString()}`);
                                Book.setTime(t, s, e, w);

                            }
                        }
                    }
                }
            });            
        }
    });

}

async function openMyFolder(folderPath: string) {
    // 1. Define the URI of the folder you want to add

    const folderUri = vscode.Uri.file(folderPath);

    // 2. Determine where to insert the new folder 
    // (Using workspace.workspaceFolders.length appends it to the end)
    const targetIndex = vscode.workspace.workspaceFolders 
        ? vscode.workspace.workspaceFolders.length 
        : 0;

    // 3. Update the workspace folders
    const success = vscode.workspace.updateWorkspaceFolders(
        targetIndex, 
        0, // Set deleteCount to 0 so you don't remove existing folders
        { uri: folderUri, name: 'My Added Folder' } // 'name' is optional
    );
    if (!success) {
        console.error('Failed to add folder to workspace.');
    }
    else{
        console.log('Folder successfully added to workspace.');
    }
    return success;
}



export function activateRunAndCapture(context: vscode.ExtensionContext) {
    let disposable = vscode.commands.registerCommand('mrrubato.mytutor.runAgent', () => {
        
        // 1. Create a WriteEmitter to stream data to the terminal UI
        const writeEmitter = new vscode.EventEmitter<string>();
        
        // 2. Define the Pseudoterminal interface
        const pty: vscode.Pseudoterminal = {
            onDidWrite: writeEmitter.event,
            open: () => {
                writeEmitter.fire('Running command\(...\r\\)n');
                
                // 3. Spawn your native command
                const child = cp.spawn('ping', ['8.8.8.8']); // Example command

                // 4. Stream stdout directly into the VS Code terminal UI
                child.stdout.on('data', (data) => {
                    // Replace raw newlines with CRLF for proper terminal formatting
                    const formattedData = data.toString().replace(/\n/g, '\r\n');
                    writeEmitter.fire(formattedData);
                });

                child.on('close', (code) => {
                    writeEmitter.fire(`\r\nProcess exited with code ${code}\r\n`);
                });
            },
            close: () => {}
        };

        // 5. Create and show the terminal instance
        const terminal = vscode.window.createTerminal({ name: "My Stream Terminal", pty });
        terminal.show();
    });

    context.subscriptions.push(disposable);
}

export function activateWorkspaceWatching(context: vscode.ExtensionContext) {
    // 1. Detect folders already opened on startup/activation
    const initialFolders = vscode.workspace.workspaceFolders;
    if (initialFolders && initialFolders.length > 0) {
        initialFolders.forEach(folder => {
            handleFolderOpened(folder, 'onStartup');
        });
    }

    // 2. Listen for folders opened dynamically during the session
    const workspaceWatcher = vscode.workspace.onDidChangeWorkspaceFolders((event) => {
        // event.added contains an array of newly opened workspace folders
        if (event.added.length > 0) {
            event.added.forEach(folder => {
                handleFolderOpened(folder, 'dynamically');
            });
        }
        
        // Optional: track closed folders as well
        if (event.removed.length > 0) {
            event.removed.forEach(folder => {
                console.log(`Folder closed: ${folder.name} (${folder.uri.fsPath})`);
            });
        }
    });

    // Clean up subscription on deactivation
    context.subscriptions.push(workspaceWatcher);

}

function handleFolderOpened(folder: vscode.WorkspaceFolder, source: 'onStartup' | 'dynamically') {
    const folderName = folder.name;
    const folderPath = folder.uri.fsPath;

    console.log(`Folder opened ${source}: ${folderName} at ${folderPath}`);
    Book.select(folderPath);
    // Place your folder-specific logic here (e.g., scanning files, initializing tools)
}

export function activateTabWatching(context) {
    // Keep an ordered list of recently used tab identifiers or URIs


    // Helper to get a unique identifier for a tab
    function getTabId(tab) {
        if (tab.input instanceof vscode.TabInputText || tab.input instanceof vscode.TabInputNotebook) {
            return tab.input.uri.toString();
        } else if (tab.input instanceof vscode.TabInputTextDiff) {
            return `diff:${tab.input.original.toString()}-${tab.input.modified.toString()}`;
        }
        return tab.label; // Fallback for webviews, settings, etc.
    }

    // Initialize current active tabs into the history list
    for (const group of vscode.window.tabGroups.all) {
        if (group.activeTab) {
            recentTabs.push(getTabId(group.activeTab));
        }
    }

    // Listen for active tab changes across groups
    context.subscriptions.push(
        vscode.window.tabGroups.onDidChangeTabs((event) => {
            // Check if active tabs changed in any group
            for (const group of vscode.window.tabGroups.all) {
                if (group.activeTab) {
                    const activeId = getTabId(group.activeTab);
                    // Move to the front of the recency array
                    recentTabs = recentTabs.filter(id => id !== activeId);

                    recentTabs.unshift(activeId);
                }
            }
        })
    );

    // Register a command to display the recency-sorted tabs
    context.subscriptions.push(
        vscode.commands.registerCommand('extension.listTabsByRecency', () => {
            const outputList = recentTabs.join('\n');
            vscode.window.showInformationMessage(`Recent Tabs:\n${outputList}`);
        })
    );
}

export function registerToolUserChatParticipant(context: vscode.ExtensionContext) {
    const handler: vscode.ChatRequestHandler = async (request: vscode.ChatRequest, chatContext: vscode.ChatContext, stream: vscode.ChatResponseStream, token: vscode.CancellationToken) => {
        if (request.command === 'list') {
            stream.markdown(`Available tools: ${vscode.lm.tools.map(tool => tool.name).join(', ')}\n\n`);
            return;
        }

        let model = request.model;
        if (model.vendor === 'copilot' && model.family.startsWith('o1')) {
            // The o1 models do not currently support tools
            const models = await vscode.lm.selectChatModels({
                vendor: 'copilot',
                family: 'gpt-4o'
            });
            model = models[0];
        }

        // Use all tools, or tools with the tags that are relevant.
        const tools = request.command === 'all' ?
            vscode.lm.tools :
            vscode.lm.tools.filter(tool => tool.tags.includes('mcpiano'));
        const options: vscode.LanguageModelChatRequestOptions = {
            justification: 'To make a request to @toolsTSX',
        };

        // Render the initial prompt
        const result = await renderPrompt(
            ToolUserPrompt,
            {
                context: chatContext,
                request,
                toolCallRounds: [],
                toolCallResults: {}
            },
            { modelMaxPromptTokens: model.maxInputTokens },
            model);
        let messages = result.messages;
        result.references.forEach(ref => {
            if (ref.anchor instanceof vscode.Uri || ref.anchor instanceof vscode.Location) {
                stream.reference(ref.anchor);
            }
        });

        const toolReferences = [...request.toolReferences];
        const accumulatedToolResults: Record<string, vscode.LanguageModelToolResult> = {};
        const toolCallRounds: ToolCallRound[] = [];
        const runWithTools = async (): Promise<void> => {
            // If a toolReference is present, force the model to call that tool
            const requestedTool = toolReferences.shift();
            if (requestedTool) {
                options.toolMode = vscode.LanguageModelChatToolMode.Required;
                options.tools = vscode.lm.tools.filter(tool => tool.name === requestedTool.name);
            } else {
                options.toolMode = undefined;
                options.tools = [...tools];
            }

            // Send the request to the LanguageModelChat
            const response = await model.sendRequest(messages, options, token);

            // Stream text output and collect tool calls from the response
            const toolCalls: vscode.LanguageModelToolCallPart[] = [];
            let responseStr = '';
            for await (const part of response.stream) {
                if (part instanceof vscode.LanguageModelTextPart) {
                    stream.markdown(part.value);
                    responseStr += part.value;
                } else if (part instanceof vscode.LanguageModelToolCallPart) {
                    toolCalls.push(part);
                }
            }

            if (toolCalls.length) {
                // If the model called any tools, then we do another round- render the prompt with those tool calls (rendering the PromptElements will invoke the tools)
                // and include the tool results in the prompt for the next request.
                toolCallRounds.push({
                    response: responseStr,
                    toolCalls
                });
                const result = (await renderPrompt(
                    ToolUserPrompt,
                    {
                        context: chatContext,
                        request,
                        toolCallRounds,
                        toolCallResults: accumulatedToolResults
                    },
                    { modelMaxPromptTokens: model.maxInputTokens },
                    model));
                messages = result.messages;
                const toolResultMetadata = result.metadatas.getAll(ToolResultMetadata);
                if (toolResultMetadata?.length) {
                    // Cache tool results for later, so they can be incorporated into later prompts without calling the tool again
                    toolResultMetadata.forEach(meta => accumulatedToolResults[meta.toolCallId] = meta.result);
                }

                // This loops until the model doesn't want to call any more tools, then the request is done.
                return runWithTools();
            }
        };

        await runWithTools();

        return {
            metadata: {
                // Return tool call metadata so it can be used in prompt history on the next request
                toolCallsMetadata: {
                    toolCallResults: accumulatedToolResults,
                    toolCallRounds
                }
            } satisfies TsxToolUserMetadata,
        };
    };

    const toolUser = vscode.chat.createChatParticipant('chat-tools-sample.tools', handler);
    toolUser.iconPath = new vscode.ThemeIcon('tools');
    context.subscriptions.push(toolUser);
}



const JZZ = require('jzz');
var myintervalLoop = null;
var numconns = 0;
export function registerPiano(context: vscode.ExtensionContext) {
    
    tree.activate(context);
    midiin.activate(context);

    myintervalLoop = setInterval(async () => {
        //check if we have new midi info?  
        let info = (await JZZ()).info();
        if (numconns !== info.outputs.length + info.inputs.length) {
            console.log("MIDI connections changed - restarting");
            numconns = info.outputs.length + info.inputs.length;
            clearInterval(myintervalLoop); //dont want multiple loops running..
            midiin.deactivate();
            tree.deactivate();
            //wait..
            await new Promise(resolve => setTimeout(resolve, 1000)); //wait 1 second
            tree.activate(context);
            midiin.activate(context);
            numconns = info.outputs.length + info.inputs.length;
        }
        else{
            console.log("MIDI connections unchanged");
            //close webview panels..
            /*
            for (const port in midiin.panels) {
                console.log(`Disposing panel for port: ${port}`);
                midiin.panels[port].dispose();
            }
            */
        }
    }, 60000); 
    

    

}

export function unregisterPiano() {
    midiin.deactivate();
    tree.deactivate();
}