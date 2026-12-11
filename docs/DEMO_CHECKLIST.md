# Before a demo

On Windows type `.\make` instead of `make`.

**30 minutes before**

- [ ] Docker is running and the internet works. The assistant needs it.
- [ ] `GROQ_API_KEY` is set in `.env`, and the usage page at https://console.groq.com shows enough free requests and tokens left for today. Do not run `make eval` on the day of a demo: it uses the same limit.
- [ ] `VITE_DEMO_MODE=true` and `APP_TODAY` is empty in `.env`.
- [ ] `make db-up`, then `make backend` and `make frontend` in two terminals.

**10 minutes before**

- [ ] `make demo-reset`. It takes under 30 seconds, **deletes everything entered since the last reset**, and fills in sales up to today. The app can stay open; reload the page afterwards.
- [ ] Open two browser windows at http://127.0.0.1:5183. Log in as **Owner – Sharma Retail** in one and **Staff – Snacks** in the other.
- [ ] Owner window: the dashboard shows today's sales for all three stores.
- [ ] Ask three questions in the owner window. The first one after a start is slower.
  - `liquor store mein low stock kya hai`: only Liquor Point items, Coca-Cola 500ml is one of them
  - `kaunse store ki sales sabse zyada hai is mahine`: Sharma Dairy
  - `Ramesh Patil ka udhaar kitna hai?`: the same amount as on the Customers page
- [ ] Reload the owner window, so the chat starts empty.

**If something goes wrong**

| You see | Do this |
| --- | --- |
| "AI not configured" | Set the key in `.env`, restart the backend |
| "The AI service is busy" | The per-minute limit. Wait a minute and leave a pause between questions |
| The same message for longer | The daily limit is used up. Show the pages and skip the chat |
| Login fails for everyone | `make db-up`, then `make demo-reset` |
