import {
  useState,
  useEffect,
  useLayoutEffect,
  useRef,
  type FormEvent,
} from "react";
import { createRoot } from "react-dom/client";
import {
  api,
  path,
  type Job,
  type Library,
  type Game,
  type Draft,
  type Catalog,
  type Models,
} from "./types";
import { Panorama } from "./art";
import "./style.css";
import { MapView, Gallery, Reference } from "./notebook";
const tabs = [
  "Scene",
  "Character",
  "People",
  "World",
  "Journal",
  "Calendar",
  "Possessions",
  "Correspondence",
  "Household",
  "Chronicle",
  "Mechanics",
  "Story Guide",
  "Gallery",
  "Commands",
  "Saves",
  "Settings",
];
const modes = ["Action", "Dialogue", "Direction", "Time", "Inquiry"];
const tips = [
  "Try “work”, “search” or a nearby route…",
  "Say something in your own words…",
  "Describe a defeat, escape, capture, injury or arrival…",
  "How long? Try “3 days”",
  "Look around, or name a possession…",
];
const prompts = [
  "Setting and era",
  "Technology, magic and beliefs",
  "People and institutions",
  "Family and personal ambitions",
  "Opening circumstances",
  "Tone and boundaries",
];
function App() {
  const [library, setLibrary] = useState<Library>({
    games: [],
    roles: [],
    jobs: [],
  });
  const [catalog, setCatalog] = useState<Catalog>({});
  const [game, setGame] = useState<Game>();
  const [draft, setDraft] = useState<Draft>();
  const [setting, setSetting] = useState("Veyra");
  const [fields, setFields] = useState<Models>({});
  const [guided, setGuided] = useState(false);
  const [config, setConfig] = useState<Models>({});
  const [busy, setBusy] = useState(false);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
  const [mode, setMode] = useState("Action");
  const [pace, setPace] = useState("Scene");
  const [tab, setTab] = useState("Scene");
  const [text, setText] = useState("");
  const [target, setTarget] = useState("");
  const [guide, setGuide] = useState("");
  const [suggest, setSuggest] = useState(false);
  const [font, setFont] = useState(20);
  const log = useRef<HTMLDivElement>(null);
  const readingOffset = useRef<number | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const world = game?.world;
  const gameURL = "/game/" + game?.branch;
  const reload = () =>
    api<Library>("").then((x) => {
      setLibrary(x);
      setJobs(x.jobs);
    });
  useEffect(() => {
    void reload();
    void api<Catalog>("/models").then(setCatalog);
    let socket: WebSocket;
    let retry: number;
    let stopped = false;
    function connect() {
      socket = new WebSocket(
        location.origin.replace(/^http/, "ws") + path + "/progress",
      );
      socket.onmessage = (e) => setJobs(JSON.parse(e.data));
      socket.onclose = () => {
        if (!stopped) retry = window.setTimeout(connect, 1500);
      };
    }
    connect();
    return () => {
      stopped = true;
      window.clearTimeout(retry);
      socket.close();
    };
  }, []);
  useLayoutEffect(() => {
    if (log.current) {
      if (readingOffset.current !== null) {
        log.current.scrollTop =
          log.current.scrollHeight - readingOffset.current;
        readingOffset.current = null;
        return;
      }
      const last = log.current.querySelector("article>div:last-child");
      log.current.scrollTop =
        game?.history.length === 1
          ? 0
          : Math.min(
              log.current.scrollHeight,
              (last as HTMLElement | null)?.offsetTop ??
                log.current.scrollHeight,
            );
    }
  }, [game]);
  const run = async (job: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await job();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not connect.");
    } finally {
      setBusy(false);
      void reload();
    }
  };
  const show = (next: Game) => {
    if (
      game?.branch !== next.branch ||
      game.world.player !== next.world.player
    ) {
      setGuide("");
      setTab("Scene");
      setTarget("");
      setMode("Action");
    }
    setGame(next);
    setDraft(undefined);
    setConfig(next.world.models);
    setText("");
  };
  const older = game?.earlier && (
    <button
      disabled={busy}
      onClick={() =>
        run(async () => {
          const page = await api<Game>(
            gameURL + "?before=" + game.history[0].revision,
          );
          if (
            page.revision !== game.revision ||
            page.world.player !== game.world.player ||
            page.branch !== game.branch
          ) {
            throw new Error("This timeline has changed. Reopen it from Saves.");
          }
          if (log.current)
            readingOffset.current =
              log.current.scrollHeight - log.current.scrollTop;
          setGame({
            ...game,
            earlier: page.earlier,
            history: [...page.history, ...game.history],
          });
        })
      }
    >
      Read earlier turns
    </button>
  );
  function act(action: string, kind = mode, person = target, models?: Models) {
    if (!game || !action.trim()) return;
    void run(async () =>
      show(
        await api<Game>(gameURL, {
          key: crypto.randomUUID(),
          revision: game.revision,
          text: action,
          mode: kind,
          target: person,
          pace,
          models,
        }),
      ),
    );
  }
  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = new FormData(e.currentTarget);
    setFields(
      Object.fromEntries([...d.entries()].map(([k, v]) => [k, String(v)])),
    );
    const premise =
      guided && setting === "Custom"
        ? prompts.map((q) => q + ": " + d.get(q)).join("\n")
        : String(d.get("premise") || "");
    void run(async () =>
      setDraft(
        await api<Draft>("/draft", {
          key: crypto.randomUUID(),
          seed: crypto.getRandomValues(new Uint32Array(1))[0],
          premise,
          name: d.get("name"),
          background: d.get("background"),
          setting,
          models: config,
        }),
      ),
    );
  }
  function modelSelect(role: string) {
    const value = config[role] || "";
    const [family, model, effort] = value.split("/");
    function update(v: string) {
      const c = { ...config };
      if (v) c[role] = v;
      else delete c[role];
      setConfig(c);
    }
    return (
      <div className="model" key={role}>
        <label>
          {role}
          <select
            value={model ? family + "/" + model : value}
            onChange={(e) =>
              update(
                e.target.value.includes("/")
                  ? e.target.value + "/" + (effort || "medium")
                  : e.target.value,
              )
            }
          >
            {role !== "Default" && <option value="">Use default</option>}
            <option value={role === "Default" ? "" : "local"}>
              Local rules
            </option>
            {Object.entries(catalog).map(([k, options]) => (
              <optgroup label={k} key={k}>
                {options.map((m) => (
                  <option key={m} value={k + "/" + m}>
                    {k} · {m}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>
        {model && (
          <select
            aria-label={role + " effort"}
            value={effort}
            onChange={(e) =>
              update(family + "/" + model + "/" + e.target.value)
            }
          >
            {["low", "medium", "high"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        )}
      </div>
    );
  }
  const models = (
    <>
      <p className="muted">
        Local rules work offline with short commands. For free-form play, select
        a signed-in subscription model. A default model also runs daily
        decisions for each principal resident.
      </p>
      {modelSelect("Default")}
      <details>
        <summary>Choose by role</summary>
        {library.roles.map(modelSelect)}
      </details>
    </>
  );
  const saves = library.games.map((g) => (
    <button
      className="save"
      key={g.id}
      onClick={() => run(async () => show(await api<Game>("/game/" + g.id)))}
    >
      {g.actor} · {g.title}{" "}
      <small>
        {g.parent ? "Branch · " : ""}Turn {g.rev} →
      </small>
    </button>
  ));
  function panel() {
    if (!world || !game) return null;
    const w = world;
    const talk = (name: string) => {
      setMode("Dialogue");
      setTarget(name);
      input.current?.focus();
    };
    const routes = Object.entries(w.routes).map(([dest, m]) => (
      <button
        className="save"
        key={dest}
        onClick={() => act("go " + dest, "Action")}
      >
        {dest}
        <small>{m} min →</small>
      </button>
    ));
    switch (tab) {
      case "Scene":
        return (
          <>
            <h2>{w.place}</h2>
            <p>{w.detail}</p>
            {w.dispute && (
              <section>
                <h3>Open dispute</h3>
                <p>{w.dispute.notice}</p>
                {w.dispute.ready && (
                  <button onClick={() => act("mediate", "Action")}>
                    Present the inspection · 8 unpaid hours
                  </button>
                )}
              </section>
            )}
            <h3>Here with you</h3>
            {w.people
              .filter((p) => p.here)
              .map((p) => (
                <button
                  key={p.name}
                  className="save"
                  onClick={() => talk(p.name)}
                >
                  {p.name}
                  <small>{p.job} ↗</small>
                </button>
              ))}
            {!w.people.some((p) => p.here) && <p>You are alone.</p>}
            <h3>Nearby</h3>
            {routes}
          </>
        );
      case "People":
        return w.people.map((p) => (
          <section key={p.name}>
            <h2>{p.name}</h2>
            <div>
              {p.job} · {p.here ? "Here" : "Elsewhere"}
            </div>
            <p>{p.appearance}</p>
            {w.debts[p.name] && (
              <p>
                You owe {p.name} {w.debts[p.name]} {w.currency}.
              </p>
            )}
            {p.here && (
              <>
                <button onClick={() => talk(p.name)}>Speak</button>
                <button onClick={() => act("visit", "Action", p.name)}>
                  Share a meal
                </button>
                <button onClick={() => act("apprentice", "Action", p.name)}>
                  Ask for a lesson · 2 {w.currency}
                </button>
                {w.debts[p.name] ? (
                  <button onClick={() => act("repay", "Action", p.name)}>
                    Repay {p.name}
                  </button>
                ) : (
                  <button onClick={() => act("loan 3", "Action", p.name)}>
                    Ask for 3 {w.currency} on loan
                  </button>
                )}
                {p.promises.length > 0 && (
                  <button onClick={() => act("fulfill", "Action", p.name)}>
                    Honour promise
                  </button>
                )}
                {p.wares.map((it) => (
                  <button
                    key={it}
                    onClick={() => act("buy " + it, "Action", p.name)}
                  >
                    Buy {it}
                  </button>
                ))}
              </>
            )}
            <button
              onClick={() => {
                setTarget(p.name);
                setText("send ");
                setMode("Action");
                input.current?.focus();
              }}
            >
              Write
            </button>
            {Object.values(p.feelings).map((s, i) => (
              <p key={i}>{s}</p>
            ))}
            {p.history.map((s, i) => (
              <blockquote key={i}>{s}</blockquote>
            ))}
          </section>
        ));
      case "Character":
        return (
          <>
            <h2>{w.player}</h2>
            <p>
              {w.occupation} · Age {w.age}
            </p>
            {w.wounds.map((x, i) => (
              <p key={i}>
                {x.cause} · {x.severity} · {x.due}
              </p>
            ))}
            {w.wounds.some((x) => x.due) && (
              <button onClick={() => act("treat", "Action")}>
                Seek treatment
              </button>
            )}
            <h3>Experience</h3>
            {w.milestones.map((s) => (
              <p key={s}>{s}</p>
            ))}
            {Object.entries(w.skills).map(([s, l]) => (
              <button key={s} onClick={() => act("train " + s, "Action")}>
                {s} ·{" "}
                {["New", "Familiar", "Trained", "Expert", "Exceptional"][l]} ·{" "}
                {w.lessons[s] || 0} days
              </button>
            ))}
            <h3>Ability</h3>
            <p>{w.culture.power_limits}</p>
            <button onClick={() => act("power", "Action")}>
              {w.power} · 1 {w.currency}
            </button>
          </>
        );
      case "World":
        return (
          <>
            <MapView
              key={w.place}
              world={w}
              travel={(dest) => act("go " + dest, "Action")}
            />
            {w.membership && <p>In service to {w.membership}</p>}
            <p>{w.culture.technology}</p>
            {w.culture.customs.map((custom, i) => (
              <p key={i}>{custom}</p>
            ))}
            {Object.keys(w.openings).length > 0 && <h3>Paid shifts</h3>}
            {Object.entries(w.openings).map(([name, shift]) => (
              <section key={name}>
                <p>
                  {name} · {shift.place}
                  <br />
                  Finish by {shift.until}
                </p>
                <button
                  disabled={w.place !== shift.place}
                  onClick={() => act("contract " + name, "Action")}
                >
                  Work 8 hours · 5 {w.currency}
                </button>
              </section>
            ))}
            <h3>Institutions</h3>
            {Object.entries(w.groups).map(([g, aim]) => (
              <p key={g}>
                {g} · {aim}{" "}
                <button onClick={() => act("help " + g, "Action")}>Help</button>
              </p>
            ))}
          </>
        );
      case "Journal":
        return (
          <>
            <h3>Projects</h3>
            {Object.entries(w.projects).map(([n, v]) => (
              <button
                key={n}
                disabled={v === 3}
                onClick={() => act("project " + n, "Action")}
              >
                {n} · {v}/3
              </button>
            ))}
            <button
              onClick={() => {
                setText("project ");
                setMode("Action");
                input.current?.focus();
              }}
            >
              New project
            </button>
            <h3>Promises</h3>
            {w.people.flatMap((p) =>
              p.promises.map((s, i) => (
                <p key={p.name + i}>
                  {p.name} · {s}
                </p>
              )),
            )}
            <h3>What you have learned</h3>
            {w.knowledge.map((x, i) => (
              <p key={i}>
                {x.claim}
                <br />
                <small>
                  {x.status} · {x.source}
                </small>
              </p>
            ))}
            <h3>Public notices</h3>
            {w.news.map((n, i) => (
              <p key={i}>{n.claim}</p>
            ))}
          </>
        );
      case "Calendar":
        return (
          <>
            <h2>{w.when}</h2>
            <p>{w.season}</p>
            {Object.entries(w.calendar).map(([n, v]) => (
              <p key={n}>
                {n} · {v}
              </p>
            ))}
            <button
              onClick={() => {
                setText("arrange 1 day for ");
                setMode("Action");
                input.current?.focus();
              }}
            >
              Set aside time
            </button>
            <p>Annual festival · {w.festival}</p>
            {["1 hour", "1 day", "1 week", "1 month"].map((s) => (
              <button key={s} onClick={() => act(s, "Time")}>
                Wait {s}
              </button>
            ))}
          </>
        );
      case "Possessions":
        return (
          <>
            <h2>
              {w.coins} {w.currency}
            </h2>
            <h3>Debts</h3>
            {Object.keys(w.debts).length === 0 && <p>Nothing owed.</p>}
            {Object.entries(w.debts).map(([name, amount]) => (
              <p key={name}>
                You owe {name} {amount} {w.currency}.{" "}
                {w.people.some(
                  (person) => person.here && person.name === name,
                ) ? (
                  <button onClick={() => act("repay", "Action", name)}>
                    Repay {name}
                  </button>
                ) : (
                  "Return to them to repay it."
                )}
              </p>
            ))}
            <h3>Belongings</h3>
            {w.items.map((it) => (
              <p key={it.name}>
                {it.name} · {it.held ? "In hand" : "On loan"}
                <br />
                {it.detail}
                <br />
                Owner · {it.owner}
              </p>
            ))}
          </>
        );
      case "Correspondence":
        return (
          <>
            <p>Select a person under People to write.</p>
            {w.letters.map((x, i) => (
              <blockquote key={i}>
                {x.sender} → {x.recipient}
                <br />
                {x.body}
              </blockquote>
            ))}
          </>
        );
      case "Household":
        return (
          <>
            <h2>{w.home}</h2>
            {w.business && <p>Enterprise · {w.business}</p>}
            {w.allegations.map((x, i) => (
              <p key={i}>{x}</p>
            ))}
            {w.allegations.length > 0 && (
              <button onClick={() => act("trial", "Action")}>
                Seek a hearing
              </button>
            )}
            {w.partner && <p>Partner · {w.partner}</p>}
            {Object.entries(w.kin).map(([n, v]) => (
              <p key={n}>
                {n} · {v}
              </p>
            ))}
            <button onClick={() => act("rent", "Action")}>
              Rent here · {w.prices.rent} {w.currency}
            </button>
          </>
        );
      case "Chronicle":
        return game.history.map((h) => (
          <details key={h.revision}>
            <summary>
              {h.when} · {h.input || "Arrival"}
            </summary>
            {h.line}
          </details>
        ));
      case "Mechanics":
        return (
          <>
            <p>Only uncertain, consequential actions need a check.</p>
            {game.history.flatMap((h) =>
              h.checks.map((x, i) => (
                <details key={h.revision + ":" + i}>
                  <summary>
                    {x.trigger} · {x.total} · {x.result}
                  </summary>
                  <p>
                    {x.marker} · {x.expression} · {x.dice.join(" + ")}
                  </p>
                  <p>{x.delta}</p>
                  <small>
                    Seed {x.seed} · {JSON.stringify(x.input)}
                  </small>
                </details>
              )),
            )}
          </>
        );
      case "Story Guide":
        return (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const q = new FormData(e.currentTarget).get("q");
              void run(async () =>
                setGuide(
                  (await api<{ text: string }>(gameURL + "/guide", { text: q }))
                    .text,
                ),
              );
            }}
          >
            <textarea
              name="q"
              placeholder="Ask privately about the story…"
              required
            />
            <button>Consult</button>
            <p>{guide}</p>
          </form>
        );
      case "Saves":
        return (
          <>
            <button
              onClick={() =>
                run(async () =>
                  show(
                    await api<Game>(gameURL + "/mark", {
                      revision: game.revision,
                      label: "Turn " + game.revision,
                    }),
                  ),
                )
              }
            >
              Bookmark this turn
            </button>
            <h3>Start a branch</h3>
            {game.marks.map((m) => (
              <button
                key={m.rev + m.label}
                onClick={() =>
                  run(async () =>
                    show(await api<Game>(gameURL + "/fork/" + m.rev, {})),
                  )
                }
              >
                {m.label}
              </button>
            ))}
            <select
              aria-label="Branch earlier"
              value=""
              onChange={(e) => {
                const r = e.target.value;
                void run(async () =>
                  show(await api<Game>(gameURL + "/fork/" + r, {})),
                );
              }}
            >
              <option disabled value="">
                Choose a turn…
              </option>
              {game.history.map((h) => (
                <option key={h.revision} value={h.revision}>
                  {h.revision} · {h.input || "Arrival"}
                </option>
              ))}
            </select>
            <h3>Timelines</h3>
            {saves}
          </>
        );
      case "Gallery":
        return (
          <Gallery
            key={JSON.stringify([game.branch, w.player, w.place])}
            world={w}
            branch={game.branch}
          />
        );
      case "Commands":
        return <Reference world={w} />;
      case "Settings":
        return (
          <>
            <label>
              Reading size
              <input
                type="range"
                min="16"
                max="27"
                value={font}
                onChange={(e) => setFont(+e.target.value)}
              />
            </label>
            {models}
            <button onClick={() => act("Change models", "Action", "", config)}>
              Save models
            </button>
          </>
        );
    }
  }
  return (
    <>
      <header>
        <button
          className="brand"
          onClick={() => {
            if (!busy) {
              setGame(undefined);
              setDraft(undefined);
              setError("");
              setConfig({});
            }
          }}
        >
          ✧ &nbsp; The Living World
        </button>
        <span>{world ? world.when : "A roleplaying chronicle"}</span>
        {game && (
          <button
            onClick={() => {
              setTab("Saves");
              document
                .querySelector(".atlas")
                ?.scrollIntoView({ block: "nearest" });
            }}
          >
            Saves
          </button>
        )}
      </header>
      {(error || busy || jobs.length > 0) && (
        <div className="status" role="status">
          {error || (busy ? "Working…" : "")}
          {error && <button onClick={() => setError("")}>Dismiss</button>}
          {jobs.map((j) => (
            <span key={j.id}>
              {" "}
              {j.completed} decisions saved{" "}
              <button
                disabled={j.running ? !!j.paused : busy}
                onClick={() =>
                  j.running
                    ? api("/pause/" + j.id, {})
                    : run(async () => {
                        const r = await api<Game | Draft>(
                          "/resume/" + j.id,
                          {},
                        );
                        if ("draft" in r) {
                          setGame(undefined);
                          setDraft(r);
                        } else show(r);
                      })
                }
              >
                {j.running ? (j.paused ? "Pausing…" : "Pause") : "Resume"}
              </button>
            </span>
          ))}
        </div>
      )}
      {!game || !world ? (
        <main className="landing">
          <div className="hero">
            <Panorama
              space={setting === "Far Lantern"}
              custom={setting === "Custom"}
            />
            <h1>{draft?.title || "A life of your own"}</h1>
          </div>
          <div className="grid">
            {draft ? (
              <section>
                <h3>Before you begin</h3>
                <h2>
                  {draft.player} · {draft.background}
                </h2>
                <p>{draft.premise}</p>
                <p>{draft.detail}</p>
                <p>{draft.culture.technology}</p>
                <p>{draft.culture.power_limits}</p>
                {draft.culture.customs.length > 0 && (
                  <details>
                    <summary>Local customs</summary>
                    {draft.culture.customs.map((custom, i) => (
                      <p key={i}>{custom}</p>
                    ))}
                  </details>
                )}
                <blockquote>{draft.public}</blockquote>
                <button
                  className="primary"
                  onClick={() =>
                    run(async () =>
                      show(await api<Game>("/approve/" + draft.draft, {})),
                    )
                  }
                >
                  Enter {draft.place} →
                </button>
                <button onClick={() => setDraft(undefined)}>Revise</button>
              </section>
            ) : (
              <form onSubmit={create}>
                <h3>New campaign</h3>
                <div className="modes">
                  {["Veyra", "Far Lantern", "Custom"].map((s) => (
                    <button
                      type="button"
                      key={s}
                      aria-pressed={s === setting}
                      onClick={() => setSetting(s)}
                    >
                      {s}
                    </button>
                  ))}
                </div>
                <p>
                  {setting === "Veyra"
                    ? "A coastal city awaits the return of its fleet. Six ships have come home. Three are missing."
                    : setting === "Far Lantern"
                      ? "A supply tender goes missing as air runs short on an orbital station."
                      : "Describe a world. Choose a subscription model below to build it."}
                </p>
                <div className="pair">
                  <label>
                    Your name
                    <input
                      name="name"
                      defaultValue={fields.name}
                      required
                      maxLength={60}
                      placeholder="Enter a name"
                    />
                  </label>
                  <label>
                    Background
                    <input
                      name="background"
                      defaultValue={fields.background || "Apprentice"}
                      required
                    />
                  </label>
                </div>
                {setting === "Custom" && (
                  <>
                    <button type="button" onClick={() => setGuided(!guided)}>
                      {guided ? "Quick premise" : "Guided interview"}
                    </button>
                    {(guided ? prompts : ["premise"]).map((q) => (
                      <label key={q}>
                        {q === "premise" ? "Premise" : q}
                        <textarea
                          name={q}
                          defaultValue={fields[q]}
                          required={q === "premise" || q === prompts[0]}
                        />
                      </label>
                    ))}
                  </>
                )}
                <details>
                  <summary>
                    Storytellers · {config.Default || "Local rules"}
                  </summary>
                  {models}
                </details>
                <button className="primary" disabled={busy}>
                  Preview campaign →
                </button>
              </form>
            )}
            <aside>
              <h3>Continue a life</h3>
              {saves.length ? (
                saves
              ) : (
                <p>
                  Your campaigns will appear here. Each turn is saved on this
                  device.
                </p>
              )}
            </aside>
          </div>
        </main>
      ) : (
        <main className="play">
          <section className="page">
            <div className="log" ref={log}>
              <Panorama
                space={world.title === "Far Lantern"}
                custom={world.custom}
              />
              <article style={{ fontSize: font }}>
                <h3>{world.title}</h3>
                <h1>{world.place}</h1>
                {older}
                {game.history.map((h) => (
                  <div key={h.revision}>
                    {h.input && <div className="input">{h.input}</div>}
                    <p>{h.reading || h.line}</p>
                    {h.checks.map((check, i) => (
                      <button
                        key={i}
                        className="check"
                        onClick={() => {
                          setTab("Mechanics");
                          document
                            .querySelector(".atlas")
                            ?.scrollIntoView({ block: "nearest" });
                        }}
                      >
                        {check.trigger} · {check.total} · {check.result} ·{" "}
                        {check.marker}
                      </button>
                    ))}
                  </div>
                ))}
              </article>
            </div>
            {world.alive ? (
              <form
                className="compose"
                onSubmit={(e) => {
                  e.preventDefault();
                  act(text);
                }}
              >
                <div className="modes">
                  {modes.map((m) => (
                    <button
                      key={m}
                      type="button"
                      aria-pressed={mode === m}
                      onClick={() => setMode(m)}
                    >
                      {m}
                    </button>
                  ))}
                </div>
                <div className="toolbar">
                  <select
                    aria-label="Person"
                    value={target}
                    onChange={(e) => setTarget(e.target.value)}
                  >
                    <option value="">Choose a person</option>
                    {world.people.map((p) => (
                      <option key={p.name} value={p.name}>
                        {p.name}
                        {p.here ? " · here" : ""}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Pace"
                    value={pace}
                    onChange={(e) => setPace(e.target.value)}
                  >
                    {[
                      "Moment",
                      "Conversation",
                      "Scene",
                      "Routine",
                      "Until needed",
                    ].map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                  <button type="button" onClick={() => setSuggest(!suggest)}>
                    Ideas
                  </button>
                </div>
                {suggest && (
                  <div>
                    {[
                      "look",
                      "work",
                      "search",
                      "train",
                      ...Object.keys(world.routes).map((x) => "go " + x),
                    ].map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => {
                          setMode("Action");
                          setText(s);
                        }}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                )}
                <div className="entry">
                  <textarea
                    aria-label="Your turn"
                    value={text}
                    ref={input}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        act(text);
                      }
                    }}
                    placeholder={tips[modes.indexOf(mode)]}
                  />
                  <button disabled={busy || !text.trim()} className="primary">
                    Send ↑
                  </button>
                </div>
              </form>
            ) : (
              <div className="compose">
                {!world.ended && (
                  <>
                    <button onClick={() => act("end")}>End story</button>
                    {world.successors.map((n) => (
                      <button
                        key={n}
                        onClick={() => act("succeed", "Action", n)}
                      >
                        Continue as {n}
                      </button>
                    ))}
                  </>
                )}
                <button
                  onClick={() => {
                    setTab("Saves");
                    document
                      .querySelector(".atlas")
                      ?.scrollIntoView({ block: "nearest" });
                  }}
                >
                  Branch earlier
                </button>
              </div>
            )}
          </section>
          <aside className="atlas">
            <select
              aria-label="Notebook"
              value={tab}
              onChange={(e) => setTab(e.target.value)}
            >
              {tabs.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <div className="panel">
              {["Chronicle", "Mechanics", "Saves"].includes(tab) && older}
              {panel()}
            </div>
          </aside>
        </main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
