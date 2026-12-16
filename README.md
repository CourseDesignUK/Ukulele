# Ciren Uke Group

A lightweight, browser-based ukulele practice app. Built with vanilla HTML, CSS and JavaScript so it can be hosted as a static GitHub Pages site.

## Features

- Chromatic microphone tuner (standard high-G G–C–E–A reference)
- Searchable starter tablature library
- Difficulty and style labels, plus locally saved favourites
- Tab reader with adjustable text size and print support
- Beginner chord reference

## Run locally

Open `index.html` in a modern browser. Microphone access for the tuner generally requires a secure context: use `https://` (for example, GitHub Pages) or `http://localhost`.

## Publish with GitHub Pages

1. Create a GitHub repository named `ukeshelf`.
2. Add `index.html` and this `README.md` to the repository root.
3. In the repository, open **Settings → Pages**.
4. Under **Build and deployment**, choose **Deploy from a branch**.
5. Select the `main` branch and `/ (root)`, then save.
6. Wait for the Pages deployment to finish. Your site URL will be shown in the Pages settings.

## Notes

- No build step, framework, server or API key is required.
- Favourites are stored in the current browser using local storage; they do not sync between devices.
- The tuner needs microphone permission and works best in a quiet environment.
- The included starter tabs are original exercises or traditional/public-domain melodies. Add only tablature you have permission to publish.

## Planned improvements

- Chord diagrams with finger positions
- Metronome and tempo controls
- Auto-scrolling tabs
- Audio playback and practice loops
- User-created tabs and import/export
- Optional cloud sync and accounts
