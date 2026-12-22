export type Models = Record<string, string>;
type Culture = { technology: string; power_limits: string; customs: string[] };
export type Draft = {
  culture: Culture;
  draft: string;
  title: string;
  player: string;
  place: string;
  premise: string;
  background: string;
  detail: string;
  public: string;
};
export type Person = {
  name: string;
  job: string;
  appearance: string;
  here: boolean;
  history: string[];
  promises: string[];
  feelings: Models;
  wares: string[];
};
export type World = {
  custom: boolean;
  culture: Culture;
  business: string;
  membership: string;
  allegations: string[];
  prices: Record<string, number>;
  season: string;
  calendar: Models;
  partner: string;
  kin: Models;
  projects: Record<string, number>;
  milestones: string[];
  title: string;
  when: string;
  player: string;
  occupation: string;
  home: string;
  place: string;
  detail: string;
  routes: Record<string, number>;
  age: number;
  people: Person[];
  places: { name: string; routes: Record<string, number> }[];
  skills: Record<string, number>;
  craft: string;
  power: string;
  lessons: Record<string, number>;
  wounds: { severity: string; cause: string; due: string }[];
  items: { name: string; owner: string; held: boolean; detail: string }[];
  coins: number;
  debts: Record<string, number>;
  currency: string;
  letters: { sender: string; recipient: string; body: string }[];
  knowledge: { claim: string; status: string; source: string }[];
  news: { claim: string; source: string }[];
  festival: string;
  groups: Models;
  dispute: { notice: string; ready: boolean } | null;
  openings: Record<string, { place: string; until: string }>;
  models: Models;
  alive: boolean;
  ended: boolean;
  successors: string[];
};
export type Check = {
  marker: string;
  trigger: string;
  expression: string;
  total: number;
  result: string;
  delta: string;
  dice: number[];
  seed: number;
  input: Record<string, number>;
};
export type Turn = {
  reading: string;
  when: string;
  revision: number;
  line: string;
  input: string;
  checks: Check[];
};
export type Game = {
  earlier: boolean;
  branch: string;
  revision: number;
  world: World;
  history: Turn[];
  marks: { rev: number; label: string }[];
};
export type Job = {
  running: boolean;
  id: string;
  branch: string;
  paused: number;
  completed: number;
};
export type Library = {
  games: {
    id: string;
    title: string;
    actor: string;
    rev: number;
    parent: string | null;
  }[];
  roles: string[];
  jobs: Job[];
};
export type Catalog = Record<string, string[]>;
export const path = "/api/v1";
export async function api<T>(url: string, body?: unknown): Promise<T> {
  const res = await fetch(
    path + url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await res.json();
  if (!res.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Please check your choices.",
    );
  return data;
}
