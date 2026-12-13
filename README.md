# Weather-aware truck routing

Enter an origin, a destination, a departure time and a load weight. The app finds three different
routes, checks the forecast at each checkpoint for the time the truck will actually be there,
applies the wind, rain, snow and load rules, and says which route to take and why.

**Live: https://weather-aware-truck-routes.vercel.app**

![New York to Boston: three routes, their risk, and the weather map](docs/screenshot.png)

Django and Django REST Framework serve the API. React, TypeScript, Vite and MapLibre draw the page.
There is no database and no API key to get. Built with help from AI coding tools.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node 22 or newer.

```sh
cd frontend && npm ci && npm run build
cd ../backend && DJANGO_DEBUG=true uv run python manage.py runserver
```

Open http://localhost:8000. `uv run` creates the virtual environment and installs the pinned
packages by itself.

To work on the frontend with live reload, leave Django running and start `npm run dev` in
`frontend` as well, then use the address it prints. Settings are listed in `.env.example`. To use a
file, copy it to `.env` and run `uv run --env-file ../.env python manage.py runserver`.

## Test it

```sh
cd backend
uv run ruff check . && uv run ruff format --check .
DJANGO_DEBUG=true uv run coverage run manage.py test && uv run coverage report

cd ../frontend
npm run lint && npm test
npx playwright install chromium   # once
npm run e2e                       # real app, made-up weather and routes, desktop and phone sizes
```

None of these use the network. Two checks do use the real services, so run them sparingly:
`uv run python live_check.py` in `backend`, and `LIVE=1 npx playwright test` in `frontend`.

## How it works

```
form -> /api/plan -> 3 routes -> checkpoints with ETAs -> forecasts -> risk -> ranking -> map
```

| Step | File in `backend/planner` |
|---|---|
| Find three different routes | `route_options.py` |
| Place checkpoints, work out ETAs and the miles each one covers | `checkpoints.py` |
| Read the forecast at a moment | `weather.py` |
| Risk table and load rules | `risk.py` |
| Rank routes and explain the result | `recommend.py` |
| Put it together | `plan.py` |
| Talk to each outside service | `clients/` |

**Three routes.** OSRM is asked for alternatives first, but often offers only one or two. For the
rest, the app asks for a route through a point placed to one side of the fastest route. A route is
kept only if it shares at most 75% of its length with every other option, takes at most 1.5 times
as long as the fastest, and does not drive in and back out of somewhere. If three such routes do
not exist (Key West to Miami has one road) the page says so instead of padding the list.

**Checkpoints.** There is one at the origin, one every 10, 25 or 50 miles, and one at the
destination. Each speaks for the road nearest to it, so it reaches halfway to its neighbours. On a
120 mile route checked every 50 miles, the checkpoints at 0, 50, 100 and 120 cover 25, 50, 35 and
10 miles. The parts always add up to the route length.

**Weather at the ETA.** OSRM gives a time for each piece of road, so ETAs follow the actual road
speeds. All times are handled in UTC and shown in the local time of each checkpoint. For an ETA of
14:20 the app uses the stronger of the 14:00 and 15:00 winds, and the rain and snow that fall from
14:00 to 15:00. Forecasts are fetched up to 100 places per request and kept for 30 minutes.

**Weather map.** The 48 hours are sent once, with the plan. Moving the slider only recolours a small
image in the browser and makes no requests. MapLibre's own heatmap layer is not used because it
shows how many points are close together, not how bad the weather is. The shading has the same five
colours as the routes.

## Choices where the brief is open

| Question | Choice |
|---|---|
| A value on a shared edge, such as 0.25 in/hr of rain | The higher, safer level. Exactly 1.00 of rain and 3.0 of snow stay Severe, because the table says "more than" for No Travel. |
| Decimals between wind bands, such as 34.5 mph | A band runs up to the next band's start, so 34.5 is Moderate. |
| Rounding | Wind to 0.1 mph, rain and snow to 0.01 in/hr, before the rules are applied. The number shown always matches its level. |
| Several conditions at once | The worst one counts, after the load rules. |
| Where No Travel ranks | Before everything else: fewest No Travel miles, then Severe, High, average risk, time. A route with any never beats a route with none. If all have some, the page says "Do not travel". |
| Average risk | Low 0, Moderate 1, High 2, Severe 3, No Travel 4, weighted by miles. |
| A small gain in risk for a long delay | The brief's order is followed exactly, so lower average risk wins even if slower. The page always states the extra time. |
| Which wind | Sustained wind at 10 metres, not gusts. |
| Rain | Open-Meteo's "rain" plus "showers", which it reports separately. |
| Hour 0 on the slider | The departure time. |

## Limits

- **Car times, not truck times.** OSRM's free server only has a car profile. It is a cautious one:
  it averaged 52 to 59 mph on Chicago to Denver and Seattle to Denver, close to a loaded truck's
  pace, so the times are used as they are. Set `TRUCK_TIME_FACTOR=1.15` to make every ETA 15% slower.
- **No truck restrictions.** Low bridges, weight limits and hazmat rules are not checked.
- **Nonstop driving.** Fuel and the legally required rest breaks are not included, so on trips over
  about 11 hours the later ETAs are earlier than a single driver could manage.
- **Forecast range.** Trips must finish, and the 48 hour map must end, within 14 days from now.
- **Long trips at 10 miles.** Over 500 forecasts in one plan is refused with a message, to stay
  under Open-Meteo's 600 a minute. New York to Los Angeles works at 25 or 50 miles.
- **Shading between checkpoints is interpolated.** It is most exact at 10 miles.
- **Speed of a first plan.** Usually 3 to 20 seconds, and up to a minute when OSRM is slow
  or a third route is hard to find. The app sends OSRM at most one request a second. The same trip with a new load, time or spacing reuses the routes.
- **Free services.** OSRM, Open-Meteo, Photon and OpenFreeMap need no key but promise no uptime, and
  Open-Meteo's free tier is for non-commercial use. Each is behind one small class, chosen in
  `config/settings.py`.

## Slider speed

Chicago to Denver and New York to Boston, dragged from 0 to 30 hours, with the real street map, in
headless Chromium on an Apple M3:

| | Median frame | 95th percentile | Worst |
|---|---|---|---|
| Graphics chip, desktop and phone sizes | 16.7 ms | 16.8 ms | 16.8 ms |
| No graphics chip (drawn by the CPU) | 16.7 to 33.3 ms | 33.4 ms | 50.1 ms |

That is a steady 60 frames a second with a graphics chip, and 30 to 60 without one. Repeat it with
`GPU=1 LIVE=1 npx playwright test` (the `GPU` setting is for a Mac). The phone rows are a phone-sized
window on the same computer, not a real phone.

## Deploy

The live copy runs on Vercel: the page is served as static files and `api/index.py` runs Django for
`/api`. `vercel.json` holds the setup, and `requirements.txt` is exported from `backend/uv.lock`. Set
`DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_HTTPS=true` and `TRUSTED_PROXIES=1`, then run `vercel deploy --prod`.
Vercel can start more than one copy of the API, so there the cache and the one-request-a-second limit
apply to each copy. To check a deployed copy: `BASE_URL=https://... LIVE=1 npx playwright test`.

For any other host, use the `Dockerfile`.

The `Dockerfile` builds one image that serves both the API and the page.

```sh
docker build -t truck-routing .
docker run -p 8000:8000 -e DJANGO_SECRET_KEY=change-me truck-routing
```

On a host, set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` (your domain), `DJANGO_HTTPS=true` and
`TRUSTED_PROXIES` (how many proxies the host puts in front, usually 1, so limits count per visitor). The
container listens on `PORT` if the host sets it, and `/api/health` is the health check. Keep one
instance: the cache and the one-request-a-second limit live in memory. Open-Meteo counts requests
per IP address, so on a shared host other people's use can trigger its "busy" message.

## Where each requirement is met

| Brief | Where |
|---|---|
| Origin, destination, departure, load | `TripForm.tsx`, checked again in `serializers.py` |
| 3 route options | `route_options.py` |
| Weather every 10, 25 or 50 miles at the ETA | `checkpoints.py`, `weather.py` |
| Risk and load rules | `risk.py`, with every boundary in `tests/test_risk.py` |
| Recommendation order | `recommend.py`, `tests/test_recommend.py` |
| Routes, checkpoints, risk, ETAs, summaries on a map | `RouteMap.tsx`, `layers.ts` |
| Heatmap with a 0 to 48 hour slider | `heatField.ts`, `HeatmapLayer.ts`, `Timeline.tsx` |
