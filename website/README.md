# trekkertracker.com: public website

A static site, no build step, no tracking, no third-party requests.

- `index.html`, `site.css`, `scene.js`, `vendor/`: the immersive 3D page. A-Frame 1.7.1 (MIT, licence in `vendor/`) is served from this folder. The 3D world is drawn in code, with no image or model files.
- `plain.html`, `style.css`: a plain, fast text version. The 3D page links to it, and it is what visitors see if their device cannot draw 3D (the 3D page also falls back to text over a gradient).

Upload everything in this folder to the domain's `public_html` folder, keeping the folder layout (Hostinger: hPanel > Websites > File Manager, or via the Hostinger connector).

Checked here with a software 3D renderer on a desktop and a phone-sized screen: all six sections frame their subject, nothing scrolls sideways, and the page makes no requests to other sites. Not tested: real phones and GPUs, and headset (VR) mode.

Before it goes live, check the contact address (`hello@trekkertracker.com`, used in `index.html` and `plain.html`) exists as a mailbox.
The scenes are illustrations, not real data. This site is only the public front page. The control room, drone, checkpoint and booking screens run on the field station and are not hosted here.
