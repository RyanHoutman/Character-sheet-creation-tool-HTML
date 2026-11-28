A4.css is used for rendering inside a browser
The rest of the stylesheets are found in the "stylesheets" folder and are loaded in using styles.js script.
This ensures that changes to the stylesheets are made to all character sheets past, present and future.

index.html is a blank sheet with a bunch of elements. Copy paste them as you wish to create the sheet you want.
The basic structure is the header with the name and race, with three columns below. On the left is the first column
which is filled with prof bonus banners, your skills and stats, and some racial/background stuff.
The second column contains your spellslots, hp, attacks and whatever you want below.
The third column are your class abilities. But you are allowed and capable to change the order as you wish.

Code for characters contains all the code of previous sheets (some more up to date than others)
Empty sheets contains the pdf versions of them.


Sheets can be opened from any folder inside the repository. The small script at the top of each sheet's <head>
searches upwards from the sheet's folder for README.md (so this file must stay in the root), with no limit on how deep the sheet is,
and sets the <base> tag to that folder, so scripts/, stylesheets/ and elements/ are always loaded from the repository root.
styles.js only contains the list of stylesheets (A4.css and everything in stylesheets/); to change which stylesheets are loaded, only edit styles.js.
When creating a new sheet, start from index.html (or any existing sheet) so the script is included, and keep it above the styles.js script.
The browser console shows a "Failed to load resource" error for every folder level the search passed; these are harmless.
For printing in edge: enable background graphics and first print to pdf and then print the pdf using your printer.
