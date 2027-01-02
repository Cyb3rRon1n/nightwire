"use client";

import { toSpend } from "../CharacterSheet";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Group, Panel, Separator, useDefaultLayout, type GroupImperativeHandle, type PanelImperativeHandle } from "react-resizable-panels";
import type { CharacterSheet, ClientMessage, StateView } from "@/lib/nightwire/protocol";
import { browserStore, readFlag, writeFlag } from "@/lib/nightwire/safeStorage";
import { momentCaption, sceneImages } from "@/lib/nightwire/feed";
import { totalUnread } from "@/lib/nightwire/phone";
import { ding } from "@/lib/nightwire/ding";
import { FeedPanel } from "./FeedPanel";
import { GalleryOverlay } from "./GalleryOverlay";
import { Music } from "./Music";
import { HowToPlay } from "./HowToPlay";
import { LeaveDialog } from "./LeaveDialog";
import { PhonePanel } from "./PhonePanel";
import { Rail } from "./Rail";
import { StatusPanel } from "./StatusPanel";
import { WorldPanel } from "./WorldPanel";
import "./play.css";

const RAIL_PX = 28;
const SCENE_ART_KEY = "nightwire-scene-art";
const CHIPS_KEY = "nightwire-chips";
const MUSIC_KEY = "nightwire-music";
const DEV_KEY = "nightwire-dev";
const SIZE_KEY = "nightwire-text-size";
const SIZES = { normal: "", large: "125%", larger: "150%" };
type Size = keyof typeof SIZES;
const NARROW = "(max-width: 1023.98px)";
const TAB_LABEL = { feed: "STORY", status: "CHARACTER", world: "MAP", phone: "PHONE" };
const TABS = ["feed", "status", "world", "phone"] as const;

function subscribeNarrow(onChange: () => void) {
  const query = window.matchMedia(NARROW);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

export function PlayScreen({ view, playerId, send, readyLabel, error, errorSeq, onLeave }: {
  view: StateView;
  playerId: string;
  send: (msg: ClientMessage) => void;
  readyLabel: string;
  error: string | null;
  errorSeq: number;
  onLeave: () => void;
}) {
  const { defaultLayout, onLayoutChanged } = useDefaultLayout({ id: "nightwire-play", storage: browserStore });
  const groupRef = useRef<GroupImperativeHandle>(null);
  const statusRef = useRef<PanelImperativeHandle>(null);
  const worldRef = useRef<PanelImperativeHandle>(null);
  const [statusCollapsed, setStatusCollapsed] = useState(false);
  const [worldCollapsed, setWorldCollapsed] = useState(true);
  const [beforeImmersive, setBeforeImmersive] = useState<Record<string, number> | null>(null);
  const immersive = beforeImmersive !== null;
  // The play screen only mounts after a websocket view arrives, so this never runs during server rendering.
  const [sceneArt, setSceneArt] = useState(() => readFlag(browserStore, SCENE_ART_KEY, true));
  const [galleryIndex, setGalleryIndex] = useState<number | null>(null);
  const moments = view.moments ?? [];
  const images = [...(view.images ?? sceneImages(view.log)), ...moments.map((m) => m.path)];
  const captions = Object.fromEntries(moments.map((m) => [m.path, momentCaption(m)]));
  const narrow = useSyncExternalStore(subscribeNarrow, () => window.matchMedia(NARROW).matches, () => false);
  const [phoneOpen, setPhoneOpen] = useState(false);
  const unread = totalUnread(view);
  const points = toSpend(view.characters[playerId] as CharacterSheet | undefined);
  const [tab, setTab] = useState<(typeof TABS)[number]>("feed");
  // Go on the district map fills the action box (never sends); seq makes the same line twice still land.
  // Cleared once the feed has used it, so a remounted feed (tab switch, resize) never refills an old line.
  const [draft, setDraft] = useState<{ text: string; seq: number } | null>(null);
  const draftCount = useRef(0);
  function go(text: string) {
    draftCount.current += 1;
    setDraft({ text, seq: draftCount.current });
    if (narrow) setTab("feed");
  }

  // The menu lay open over every screen until Menu was pressed again (screen test 2027-01-01).
  const menuRef = useRef<HTMLDetailsElement>(null);
  const closeMenu = () => menuRef.current?.removeAttribute("open");
  useEffect(() => {
    const outside = (e: PointerEvent) => { if (!menuRef.current?.contains(e.target as Node)) closeMenu(); };
    window.addEventListener("pointerdown", outside);
    return () => window.removeEventListener("pointerdown", outside);
  }, []);

  // The phone's Back button left the game from the map, the character page or a big picture; now it goes back to the story.
  const away = narrow && (tab !== "feed" || galleryIndex !== null);
  useEffect(() => {
    if (!away) return;
    let popped = false;
    const back = () => { popped = true; setTab("feed"); setGalleryIndex(null); };
    window.history.pushState({ ...window.history.state }, "");
    window.addEventListener("popstate", back);
    return () => {
      window.removeEventListener("popstate", back);
      if (!popped) window.history.back();
    };
  }, [away]);

  const [chips, setChips] = useState(() => readFlag(browserStore, CHIPS_KEY, true));
  // Developer mode: 👍/👎 under every newest turn (spec 2026-11-22 liked turns); players only see calm check-ins.
  const [dev, setDev] = useState(() => readFlag(browserStore, DEV_KEY, false));
  function toggleDev() {
    writeFlag(browserStore, DEV_KEY, !dev);
    setDev(!dev);
  }
  const [size, setSize] = useState<Size>(() => { const s = browserStore.getItem(SIZE_KEY); return s === "large" || s === "larger" ? s : "normal"; });
  useEffect(() => {
    browserStore.setItem(SIZE_KEY, size);
    document.documentElement.style.fontSize = SIZES[size];
    return () => { document.documentElement.style.fontSize = ""; };
  }, [size]);
  const [music, setMusic] = useState(() => readFlag(browserStore, MUSIC_KEY, true));
  // A new text dings, wherever the player is looking.
  const texts = Object.values(view.phone.threads).flat().length + unread;
  const heardTexts = useRef(texts);
  useEffect(() => {
    if (music && unread > 0 && texts > heardTexts.current) ding();
    heardTexts.current = texts;
  }, [texts, unread, music]);
  function openPhone() {
    if (narrow) setTab("phone");
    else setPhoneOpen(true);
  }
  function toggleMusic() {
    writeFlag(browserStore, MUSIC_KEY, !music);
    setMusic(!music);
  }
  function toggleChips() {
    writeFlag(browserStore, CHIPS_KEY, !chips);
    setChips(!chips);
  }
  function toggleSceneArt() {
    writeFlag(browserStore, SCENE_ART_KEY, !sceneArt);
    setSceneArt(!sceneArt);
  }

  function resetLayout() {
    setBeforeImmersive(null);
    statusRef.current?.expand();
    statusRef.current?.resize("20");
    worldRef.current?.collapse();
  }

  function toggleImmersive() {
    if (beforeImmersive) {
      groupRef.current?.setLayout(beforeImmersive);
      setBeforeImmersive(null);
    } else {
      setBeforeImmersive(groupRef.current?.getLayout() ?? null);
      statusRef.current?.collapse();
      worldRef.current?.collapse();
    }
  }

  // Ctrl/Cmd+K used to open the sheet pop-over; the sheet now lives in the Status panel.
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setPhoneOpen(false);
        if (menuRef.current?.open && menuRef.current.contains(document.activeElement)) menuRef.current.querySelector("summary")?.focus();
        closeMenu();
      }
      if (event.key === "k" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        const panel = statusRef.current;
        if (panel?.isCollapsed()) panel.expand();
        else panel?.collapse();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const watchCollapsed = (set: (collapsed: boolean) => void) => (size: { inPixels: number }) => set(size.inPixels <= RAIL_PX + 1);

  return (
    <div className="nw-play flex h-dvh w-full flex-col" data-phone-open={!narrow && phoneOpen && worldCollapsed ? "true" : undefined}>
      <a href="#nw-action" className="nw-skip" onClick={(e) => { e.preventDefault(); if (narrow) setTab("feed"); setTimeout(() => document.getElementById("nw-action")?.focus()); }}>Go to the writing box</a>
      <header className="nw-play-header">
        <span style={{ color: "var(--nw-cyan)", fontWeight: 700, letterSpacing: ".22em" }}>NIGHTWIRE</span>
        <span className="flex-1" />
        <HowToPlay goal={view.active_objectives[0]} code={view.session_id} />
        {!narrow && !immersive && (
          <button type="button" className="nw-chip" aria-pressed={!worldCollapsed} onClick={() => (worldCollapsed ? worldRef.current?.resize("26") : worldRef.current?.collapse())}>Map</button>
        )}
        {!narrow && (
          <button type="button" className="nw-chip" aria-pressed={phoneOpen} aria-label={unread ? `Phone, ${unread} unread` : "Phone"} onClick={() => setPhoneOpen(!phoneOpen)}>
            Phone{unread > 0 && <b className="nw-badge" aria-hidden="true">{unread}</b>}
          </button>
        )}
        <details ref={menuRef} className="nw-menu">
          <summary className="nw-chip">Menu</summary>
          <div className="nw-menu-list">
            <button type="button" className="nw-chip" onClick={() => setSize(size === "normal" ? "large" : size === "large" ? "larger" : "normal")}>Text size: {size}</button>
            <button type="button" className="nw-chip" aria-pressed={sceneArt} onClick={toggleSceneArt}>Scene art {sceneArt ? "on" : "off"}</button>
            <button type="button" className="nw-chip" aria-pressed={music} onClick={toggleMusic}>Sound {music ? "on" : "off"}</button>
            <button type="button" className="nw-chip" aria-pressed={chips} onClick={toggleChips}>Suggestions {chips ? "on" : "off"}</button>
            <button type="button" className="nw-chip" aria-pressed={dev} onClick={toggleDev} title="Developer mode: rate every turn">Rate turns {dev ? "on" : "off"}</button>
            <button type="button" className="nw-chip" disabled={images.length === 0} onClick={() => { setGalleryIndex(images.length - 1); closeMenu(); }}>Gallery · {images.length}</button>
            {!view.in_combat && <button type="button" className="nw-chip" title="Take turns: everyone rolls to see who goes first" onClick={() => { send({ type: "roll_initiative" }); closeMenu(); }}>Start a fight</button>}
            {!narrow && (
              <>
                <button type="button" className="nw-chip" aria-pressed={immersive} onClick={toggleImmersive}>Immersive view</button>
                <button type="button" className="nw-chip" onClick={resetLayout}>Reset layout</button>
              </>
            )}
            <span className="nw-menu-note" role="status">{readyLabel}</span>
            <LeaveDialog hook={view.hook} name={view.characters[playerId]?.name ?? ""} code={view.session_id} onLeave={onLeave} />
          </div>
        </details>
      </header>
      {readyLabel !== "Connected" && <p className="nw-lost" role="status">No signal. Trying again… What you send will wait.</p>}
      {narrow ? (
        <>
          <div className="min-h-0 flex-1">
            {tab === "feed" && <FeedPanel view={view} playerId={playerId} send={send} error={error} errorSeq={errorSeq} sceneArt={sceneArt} chips={chips} dev={dev} onOpenGallery={setGalleryIndex} onOpenPhone={openPhone} draft={draft} onDraftTaken={() => setDraft(null)} compact />}
            {tab === "status" && <StatusPanel view={view} playerId={playerId} send={send} error={error} errorSeq={errorSeq} onSay={go} />}
            {tab === "world" && <WorldPanel view={view} playerId={playerId} onGo={go} />}
            {tab === "phone" && <PhonePanel view={view} send={send} />}
          </div>
          <nav aria-label="Panels" className="nw-tabs">
            {TABS.map((t) => (
              <button key={t} type="button" aria-current={tab === t ? "page" : undefined} aria-label={t === "phone" && unread ? `Phone, ${unread} unread` : t === "status" && points ? `Character, ${points} to spend` : undefined} onClick={() => setTab(t)}>
                {TAB_LABEL[t]}{t === "status" && points > 0 && <b className="nw-badge" data-kind="gain" aria-hidden="true">+</b>}{t === "phone" && unread > 0 && <b className="nw-badge" aria-hidden="true">{unread}</b>}
              </button>
            ))}
          </nav>
        </>
      ) : (
      <Group orientation="horizontal" groupRef={groupRef} defaultLayout={defaultLayout} onLayoutChanged={onLayoutChanged} className="min-h-0 flex-1">
        <Panel id="status" panelRef={statusRef} defaultSize="20" minSize="14" collapsible collapsedSize={RAIL_PX} onResize={watchCollapsed(setStatusCollapsed)}>
          {statusCollapsed
            ? <Rail label="Character" side="left" onOpen={() => statusRef.current?.expand()} />
            : <StatusPanel view={view} playerId={playerId} send={send} error={error} errorSeq={errorSeq} onSay={go} />}
        </Panel>
        <Separator className="nw-separator" aria-label="Resize status panel" />
        <Panel id="feed" defaultSize="58" minSize="40">
          <FeedPanel view={view} playerId={playerId} send={send} error={error} errorSeq={errorSeq} sceneArt={sceneArt} chips={chips} dev={dev} onOpenGallery={setGalleryIndex} onOpenPhone={openPhone} draft={draft} onDraftTaken={() => setDraft(null)} />
        </Panel>
        <Separator className="nw-separator" aria-label="Resize world panel" />
        <Panel id="world" panelRef={worldRef} defaultSize={RAIL_PX} minSize="14" collapsible collapsedSize={RAIL_PX} onResize={watchCollapsed(setWorldCollapsed)}>
          {worldCollapsed
            ? <Rail label="Map" side="right" onOpen={() => worldRef.current?.expand()} />
            : <WorldPanel view={view} playerId={playerId} onGo={go} />}
        </Panel>
      </Group>
      )}
      {!narrow && phoneOpen && (
        <div className="nw-phone-float">
          <PhonePanel view={view} send={send} onClose={() => setPhoneOpen(false)} />
        </div>
      )}
      <Music track={view.music} ambience={view.ambience} on={music} />
      <GalleryOverlay images={images} captions={captions} openIndex={galleryIndex} onClose={() => setGalleryIndex(null)} />
    </div>
  );
}
