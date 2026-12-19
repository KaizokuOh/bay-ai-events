# Bayline

Find in-person AI events in Shenzhen and Hong Kong. Switch between English and Chinese, browse cards or a compact list, and filter by city, start date, topic, format, price and event language. All times use UTC+8.

- Click **Discover** to clear the search and filters. The wide layout offers one-click date choices. On narrow screens, choose **All dates** to open the date menu. List view groups results by local start date.
- Use **Format** to focus on workshops, talks, meetups, conferences, expos or hackathons.
- Search by event name, venue, organizer or keyword. Press `/` to focus the search box. Each search word must match somewhere in the listing.
- Choose any combination of **LLMs & NLP**, **AI Agents**, **Computer Vision**, **Embodied AI**, **AI4Science**, **ML Theory & Methods**, **Chips & Data Centers** and **Others**. An event matches if it has at least one selected topic. Others is reserved for events outside those seven fields.
- The default view shows upcoming starts. Choose **Today** to include sessions that started earlier today and are still running. Multi-day events appear under their first date.
- The event language filter works independently of the site's display language. Choose **English**, **Mandarin** or **Cantonese** independently. Bilingual events and events with live interpretation match both languages. Informal assistance alone does not qualify. Select **Not listed** to see events with no specific spoken language.
- **Likely** marks estimates from an event’s announcement. They count in the language filters. Explicit declarations take priority. English UI translations and the city alone never determine an event’s language. A substantial Chinese announcement for a Shenzhen event suggests Mandarin. Several distinct colloquial Cantonese expressions suggest Cantonese. A Hong Kong address or traditional characters alone do not establish a spoken language.
- Open a listing for its source, organizer website or registration link. Some listings are available in only one language. Verify fees, times and access requirements with the organizer.

### Restore Calendar, Saved and calendar downloads

The public layout hides the Calendar and Saved tabs, bookmarks and **Add to calendar** controls. In `index.html`, change `<body data-personal-tools="hidden">` to `<body>` and commit to `main`. This restores all the controls on the next deployment. Restore the attribute to hide them again. Bookmarks stay in the current browser on that device. An iCalendar download captures the event as it appeared at download time.

The header displays the maintainer’s name, role and email. To adapt the site for another maintainer, edit the contact block in `index.html` and the two role translations in `app.js`.

## Publish on GitHub Pages

Use a public repository for free GitHub Pages hosting. The supplied workflow uses a standard GitHub-hosted Linux runner and the built-in GitHub token. It needs no paid service or event API key.

### Automatic setup on your computer

1. Install [Git](https://git-scm.com/downloads), [GitHub CLI](https://cli.github.com/) and [Python 3.12](https://www.python.org/downloads/).
2. Unzip the project including the hidden .github folder. Open a terminal in the extracted project folder.
3. On Windows run `py publish.py`. On macOS or Linux run `python3 publish.py`. Follow GitHub's sign-in prompt. If already signed in, verify the account first using `gh auth status`.

The setup script creates a new public repository named **bay-ai-events** in your personal account. It uploads the project, enables Pages, adds the workflow, and watches the first deployment. It stops if the repository name is taken. The final site address will be https://YOUR-USERNAME.github.io/bay-ai-events/ unless your account uses a custom domain.

### Manual setup or recovery

1. Create an empty [public repository](https://github.com/new) named **bay-ai-events**. Use main as the default branch. If the script already created this repository, open that one.
2. Upload all the files in the project file list below except the workflow, which is added in step 4. Commit to main. Skip files already uploaded.
3. Under **Settings → Pages → Build and deployment → Source**, select **GitHub Actions**.
4. If missing, create **.github/workflows/pages.yml** using **Add file → Create new file**. Copy the exact contents of the matching file from the ZIP. Commit to main. Uploading only the ZIP will not deploy a website.
5. Open **Actions → Refresh and publish Bayline**. If needed, use **Run workflow** on main. Open the URL shown under the successful publish job.
6. If the GitHub CLI previously lacked the workflow permission, use the web editor for step 4. If the site deploys but the cache commit is rejected, check branch rules and Actions permissions in the repository.

## Daily operation

**GitHub Actions checks 32 source groups on every refresh.** The scheduled run starts at 08:47 in Shenzhen and Hong Kong (00:47 UTC). GitHub may delay a scheduled job. A push to `main` also triggers a refresh unless the only changes are to `README.md` or `publish.py`. For an immediate check, open **Actions → Refresh and publish Bayline → Run workflow**.

Each run tests the code, collects public listings, checks dates and locations, assigns topics, merges duplicates and publishes the site. Click the update time in the header or **Sources** in the footer to inspect the latest successful check for each group. A group may cover several calendars and can return no matching events.

| Source groups | Coverage |
| --- | --- |
| 6 core feeds | Yat’s List for each city, Shenzhen Assistant, GMAsia, HKSTP and HKUST Computer Science and Engineering |
| 9 Hong Kong university groups | HKUST University Event Calendar, CUHK Computer Science and Engineering, HKU Computer Science and Law Tech, PolyU Computing, EEE and ISE, CityUHK Computer Science and Data Science |
| 6 Shenzhen academic groups | CUHK-Shenzhen’s schools of AI and Data Science, Shenzhen Loop Area Institute, SUSTech general events, invited statistics talks and colloquia |
| 6 local technology groups | AIEventNow for both cities, Lianpu, SZMeetups, Greater Bay Area AI Calendar, WaytoAGI |
| 3 Luma groups | Hong Kong city and topic calendars, Shenzhen builders and robotics, AI communities and startups |
| 2 additional directories | Hong Kong ASTRI and Eventbrite Hong Kong |

If a group fails, the refresh can reuse its unexpired listings for up to seven days after its last successful check. If all groups fail, the current site stays live. The browser hides expired entries and checks for updates every 15 minutes while visible and when you return to the tab. GitHub can disable scheduled jobs in public repositories after 60 days of inactivity. If updates stop, check the Actions tab and re-enable the workflow if needed.

### Optional ChatGPT search

A separate ChatGPT scheduled search can check the web around **07:00 UTC+8** for events outside the 32 groups and update `web_events.json`. It requires its own schedule and write access to the repository. The installer configures GitHub Pages and Actions only. A commit to that file triggers a refresh, and the regular 08:47 run proceeds independently.

Public forums and WeChat posts can provide leads for reviewed listings. Check the organizer, date, physical location, eligibility and AI programme before adding a lead. Private chats are outside the automated refresh.

To add an announcement by hand, follow an existing entry in `curated.json`. Both input files use JSON arrays. For curated events, set `"languages": ["en", "cmn"]` for English and Mandarin or use a single code. Use `cmn` for Mandarin and `yue` for Cantonese when specified. Omit the field if unknown. Include a title, city (`sz` or `hk`), event type, venue, start and organizer URL. For a known time, use a timestamp such as `2027-01-17T10:00:00+08:00`. For an unknown time, use a date such as `2027-01-17`. Date-only end dates are inclusive. The refresh drops expired entries. It regenerates `events.json`, so edits to that output will be overwritten.

## Data and images

- [Yat’s List (yatslist.com)](https://yatslist.com/) supplies city listings, translations and registration links. Event details credit the source. Public calendars and keyword searches may miss events or misclassify them.
- The refresh checks English and Chinese titles and programme descriptions. The Chips & Data Centers topic requires a specific focus such as chip design, GPU architecture or data center cooling. General mobile computing alone does not qualify.
- When available, the browser loads an event cover directly from the source’s image host without a referrer. If that image is missing or blocked, the site displays an illustrative photograph and credits its photographer in the event details. The bundled photographs use the [Unsplash License](https://unsplash.com/license). The former skyline illustration is kept as an unused asset. Daily updates generate no new images.

## Project file list

| Purpose | Files |
| --- | --- |
| Public site | `index.html`, `style.css`, `app.js`, `bayline.svg`, `dmsans.woff2`, `OFL.txt`, `harbour.webp`, `events-a.webp`, `events-b.webp`, `events.json` |
| Supplemental listings | `curated.json`, `web_events.json` |
| Collection and merging | `refresh.py`, `academic.py`, `languages.py`, `photos.py`, `event_topics.py`, `event_duplicates.py` |
| Additional sources | `campus_sources.py`, `stat_sources.py`, `forum_sources.py`, `directory_sources.py`, `hk_sources.py`, `industry_sources.py`, `luma_sources.py`, `sz_sources.py` |
| Offline tests | `test_campus_sources.py`, `test_forum_sources.py`, `test_stat_sources.py`, `test_events.py`, `test_announcement_languages.py`, `test_event_duplicates.py`, `test_directory_sources.py`, `test_hk_sources.py`, `test_industry_sources.py`, `test_luma_sources.py`, `test_sz_sources.py` |
| Setup and deployment | `README.md`, `publish.py`, `requirements.txt`, `.github/workflows/pages.yml` |

Only the public site files are deployed to Pages. All listed files are visible in the public GitHub repository.

## Local maintenance

Use Python 3.12. Install dependencies and run checks in the project directory.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python refresh.py
python -m http.server 8000 --bind 127.0.0.1
```

Visit http://127.0.0.1:8000/. Opening index.html directly from disk can block JSON loading.

See [Pages setup](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) and [GitHub schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
