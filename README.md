# Moxley

Moxley is an add-on for Claude (Claude calls it a plugin). It gives Claude a task list, notes about you and your business, and a few working habits, all kept in one folder on your own computer that you choose.

Your files and Moxley's code live in separate places. Updating or removing Moxley never touches your files.

## If you already have Merlin

Merlin is the earlier name of Moxley. Keep using it. Merlin tells you in a chat when it is time to move, and the steps are three clicks. Your files stay where they are. Please do not install Moxley beside it on your own before that.

## What you need

- A Mac with the Claude desktop app and a paid Claude plan (Pro or Max).
- About 20 minutes.
- No GitHub account and no Terminal.

## Install in the Claude app

1. Make your business folder. We recommend Dropbox, so it is backed up: in Finder, click **Dropbox** in the sidebar, choose **File > New Folder**, and name it after your business, for example **Acme Tile**. No Dropbox? Make it in **Documents** instead. This folder holds what Moxley learns about you and the business, your task list, and a folder for each job or client. Moxley works while Dropbox is syncing, on a Mac and on Windows. If a step ever says a file is open in another program, try it again in a minute. If it happens again on Windows, quit Dropbox (right-click its icon by the clock, then **Quit**), do the step, and open Dropbox again. Pausing Dropbox is not enough. Once the folder is made, do not move or rename it. If we sent you a folder already set up for your business, use that one instead.
2. Open the Claude app, click the **Code** tab, and open your business folder. Keep the Code tab open on it for the rest of the install.
3. Click your name (your profile), then **Settings**. Scroll down to the **Customize** section and click **Plugins**.
4. Add the Moxley catalog, which Claude calls a marketplace. Click **Add**, then **Add custom marketplace**, then **Add from repository**. Paste the full address and click **Sync**. If the app offers to connect GitHub, skip it: Moxley does not need a GitHub account.

   ```
   https://github.com/marckleinmann/praxis-plugins
   ```

5. Next to **Moxley**, click **Add**.
6. Go back to the Code tab, still open on your business folder, and start a new conversation.
7. Type `/moxley:setup`. Setup offers the folder you have open as your business folder. Say yes. It makes one folder inside it where Moxley keeps its own files, called Moxley's HQ folder and named after your business folder with **-HQ** at the end. Your projects stay beside it, in the business folder. Setup copies a few starter files into the HQ folder, asks some short questions about you and your business, and offers to set up your first project. In a folder we prepared, it reads back what is already there and asks only about what is missing.

Use the business folder from one Mac at a time: two Macs changing it at once can leave "conflicted copy" files.

No folder question appears when you add Moxley. That is expected: setup asks for it.

On claude.ai you can add the same catalog under **Customize**, **Plugins**, **Add**: choose to add a marketplace, pick the option that takes a web address, and paste the address above.

## What runs on your computer

Moxley opens a home page beside your chat: your projects, your notes about yourself and your company, and your settings. To show it, Moxley starts one small program on your computer.

- It answers only this computer. Nothing on your network or the internet can reach it.
- It shows the business folder you chose in setup, and nothing else on your computer, except a folder someone shared with you that your Moxley settings file names (see below).
- It never writes in your business folder. It keeps its own few files in a folder named `.merlin/home` in your home folder: your two page settings, the list of business folders it may show, and a short log with no names or paths in it.
- Besides showing pages, it can do seven things, and only when your own Moxley home asks: save the two page settings, open one of your project folders in Finder or File Explorer, start a new Claude chat on one of your projects, open a moxleyai.com page in your browser, ask an installed Moxley add-on for its list of projects and the address of each project's page, open a field app page your Moxley settings file names in your browser, and show a page file that your Moxley settings file names, either from your business folder or from a folder someone shared with you. That page is locked so that it cannot reach your Moxley home or this program and loads nothing from the internet. A link in that page can still open a website in a new window. A shared folder that is unshared or removed drops out of the home at once.
- It starts with the first new chat and stops by itself after 8 hours without use.
- To stop the home from opening, say "turn off the Moxley home". To bring it back, say "turn the Moxley home back on".
- Removing Moxley stops the program and deletes that folder.

It needs Python 3.8 or later, which setup already checks for. Without Python the home does not open and everything else works as before.

## Update

Click your name, then **Settings**, and scroll down to **Plugins**. Click **Sync** on **praxis-plugins**, then update **Moxley**. Start a new conversation afterwards.

## Remove

1. Type `/moxley:setup --remove`. It undoes what setup changed outside your business folder.
2. In **Settings**, **Plugins**, remove **Moxley**, then remove the **praxis-plugins** catalog.
3. If you also added Moxley on claude.ai, remove it there too. Removing it in one place does not remove it in the other.

Your business folder and every file in it stay where they are.

## Terminal route (developers only)

```
claude plugin marketplace add https://github.com/marckleinmann/praxis-plugins
claude plugin install moxley@praxis-plugins
```

Then run `/moxley:setup` in a Claude Code session. A terminal install can also set the plugin option "Your business folder"; when it is set, it wins over the folder setup records.

## Licence

See `LICENSE` and `NOTICE` in this repository.
