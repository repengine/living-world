import { useState } from "react";
import type { World } from "./types";

// Only known exits are drawn. The layout is topological, distances come from the routes.
export function MapView({
  world,
  travel,
}: {
  world: World;
  travel: (s: string) => void;
}) {
  const [focus, setFocus] = useState(world.place);
  const visited = world.places.find((loc) => loc.name === focus);
  const routes = Object.entries(visited?.routes || world.routes);
  const pos = (i: number) => ({
    x: 143 + 88 * Math.cos((2 * Math.PI * i) / routes.length - 0.4),
    y: 107 + 77 * Math.sin((2 * Math.PI * i) / routes.length - 0.4),
  });
  return (
    <section>
      <label>
        View routes from
        <select value={focus} onChange={(e) => setFocus(e.target.value)}>
          {world.places.map((loc) => (
            <option key={loc.name}>{loc.name}</option>
          ))}
        </select>
      </label>
      <svg
        viewBox="0 0 286 214"
        className="map"
        aria-label={"Connections from " + focus}
      >
        {routes.map(([site, minutes], i) => {
          const { x, y } = pos(i);
          return (
            <g
              key={site}
              onClick={() => {
                if (world.places.find((p) => p.name === site)) setFocus(site);
              }}
            >
              <line
                x1={143}
                y1={107}
                x2={x}
                y2={y}
                stroke="#977b58"
                strokeDasharray="4 4"
              />
              <circle
                cx={x}
                cy={y}
                r={6}
                fill={
                  world.places.find((p) => p.name === site)
                    ? "#184641"
                    : "#f7f1db"
                }
                stroke="#184641"
              />
              <text x={x} y={y + 18} textAnchor="middle">
                {site.slice(0, 17)}
              </text>
              <title>
                {site} · {minutes} minutes
              </title>
            </g>
          );
        })}
        <circle cx={143} cy={107} r="9" fill="#9d4929" />
        <text x={143} y={130} textAnchor="middle">
          {focus}
        </text>
      </svg>
      {routes.map(([dest, m]) => (
        <button
          className="save"
          key={dest}
          disabled={world.place !== focus}
          onClick={() => travel(dest)}
        >
          {dest}
          <small>{m} min →</small>
        </button>
      ))}
    </section>
  );
}

function pictures(scope: string): Record<string, string> {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(scope) || "{}");
    if (!data || typeof data !== "object" || Array.isArray(data)) return {};
    return Object.fromEntries(
      Object.entries(data).filter(
        ([, uri]) =>
          typeof uri === "string" &&
          uri.length < 1333400 &&
          /^data:image\/(jpeg|png|webp);base64,[A-Za-z0-9+/]+=*$/.test(uri),
      ),
    );
  } catch {
    return {};
  }
}

export function Gallery({ world, branch }: { world: World; branch: string }) {
  const scope = "gallery:" + branch + ":" + world.player;
  const [images, setImages] = useState<Record<string, string>>(() =>
    pictures(scope),
  );
  const [subject, setSubject] = useState(world.place);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  function save(next: Record<string, string>) {
    try {
      localStorage.setItem(scope, JSON.stringify(next));
      setImages(next);
      setMessage("");
    } catch {
      setMessage("Browser storage is full. Remove a picture first.");
    }
  }
  async function load(file: File) {
    if (
      !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
      file.size > 1000000
    ) {
      setMessage("Choose a PNG, WebP or JPEG smaller than 1 MB.");
      return;
    }
    setLoading(true);
    try {
      const uri = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      const picture = new Image();
      picture.src = uri;
      await picture.decode();
      save({ ...pictures(scope), [subject]: uri });
    } catch {
      setMessage("This picture could not be read. Choose a different image.");
    } finally {
      setLoading(false);
    }
  }
  return (
    <section>
      <h3>Personal gallery</h3>
      <p>
        Attach a portrait or scene from your device. Pictures stay in this
        browser for this timeline.
      </p>
      <label>
        Subject
        <select value={subject} onChange={(e) => setSubject(e.target.value)}>
          {[
            world.player,
            ...world.people.map((x) => x.name),
            ...world.places.map((x) => x.name),
          ].map((x, i) => (
            <option key={i}>{x}</option>
          ))}
        </select>
      </label>
      <input
        aria-label="Attach picture"
        disabled={loading}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) void load(f);
        }}
      />
      {message && <p role="alert">{message}</p>}
      {Object.entries(images).map(([k, src]) => (
        <figure style={{ margin: "1rem 0" }} key={k}>
          <img style={{ width: "100%" }} src={src} alt={k} />
          <figcaption>
            {k}{" "}
            <button
              onClick={() => {
                const next = pictures(scope);
                delete next[k];
                save(next);
              }}
            >
              Remove
            </button>
          </figcaption>
        </figure>
      ))}
    </section>
  );
}

export function Reference({ world }: { world: World }) {
  const [local, other] = Object.keys(world.groups);
  const exit = Object.keys(world.routes)[0];
  const commands = [
    [
      "Move",
      "go " + exit + " · explore a new landmark · look · search · power",
    ],
    [
      "Daily life",
      "work · train · test Fighting · project Repair a table · rent · establish Workshop",
    ],
    [
      "With a person",
      "talk Can you help? · visit · promise I will come back · fulfill · apprentice · loan 3 · repay · marry · separate",
    ],
    [
      "Possessions",
      "buy Keepsake · borrow Keepsake · return Keepsake · give Keepsake · steal Keepsake",
    ],
    ["Correspondence", "send Meet me at noon · intercept"],
    [
      "Society",
      `join ${local} · help ${local} · supply ${local} · petition ${other} · negotiate ${other} · battle ${other}` +
        (world.dispute ? " · mediate" : ""),
    ],
    ["Time", "wait 3 days · arrange 2 hours for lunch"],
    [
      "Danger",
      "fight · persuade · treat · trial · attempt cross a broken beam",
    ],
  ];
  return (
    <section>
      <h3>Local commands</h3>
      <p>
        Use names from the current setting. Select a person beside the input
        before acting with them.
      </p>
      {commands.map(([label, text]) => (
        <details key={label}>
          <summary>{label}</summary>
          {text.split(" · ").map((c) => (
            <div key={c}>{c}</div>
          ))}
        </details>
      ))}
    </section>
  );
}
