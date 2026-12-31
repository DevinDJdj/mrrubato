# Project: mrroboto

## Stack
- Typescript for Web UI when possible
- Javascript for existing javascript web components
- Typescript 'extensions/vscode/codetutor' extension
- Python core for everything else

## Project layout
- 'extensions/vscode/codetutor/' is a Typescript vscode extension
- 'extensions/trey/' is a Python UI for visualizing and interacting with data
- 'extensions/handsfree/' is a Chrome Extension
- 'web/public/' is a firebase project for visualizing and sharing data
- 'analyze/' is for analyzing recordings and midi data
- 'generate/' is for generation tools and scripts
- 'book/' contains notes about how the project was developed.  Reference this to understand the thinking of the developer before editing files.  
- 'genbook/' contains commands which were run in the past.  And is the only text folder which should be edited.  List useful commands which are run during any installation or testing here.  Do not repeat excessively.  

## Coding rules
- New project folders created can be written in any language
- Existing directories that only have text files or non-code files should not be edited
- Try to follow coding patterns based on existing files
- Try to use minimal dependencies on external libraries
- Use and improve existing code in this repository before searching for external dependencies
- Do not use external libraries without recent versions

## Testing and Verification
- Any test scripts should be created in subdirectories of 'test/'
- Check log output from prior runs, and compare with subsequent runs.  If there is not at least 90% functional match, consider the test failed.  
- Check console.log for Typescript or Javascript
- Check logger output and terminal output for Python scripts
- Maintain log output files over time for runs in 'output/' subdirecotries.  Only keep these files if the test was considered a success and code was modified.  

## Shell interaction
- DO NOT EDIT files outside of the base directory for the project.  Some scripts will create and edit these files, but no Agent interaction should directly edit these files.  
- Run shell scripts as needed in powershell or Ubuntu, but all scripts run should reference files inside the base directory of the project.  

