export interface CharacterSheet {
  player_id: string
  name: string
  role: string
  lifepath: string
  attributes: Record<string, number>
  health: number
  max_health: number
  armor: number
  conditions: string[]
  inventory: string[]
  portrait_path: string | null
  portraits?: string[]  // every drawing kept to choose from, oldest first
  figure?: { of?: string; outfit?: string; front?: string; side?: string; back?: string }  // the whole character, drawn from the portrait in `of`
  style?: { hair?: string; wear?: string; draw?: boolean }  // how they look now; draw: that drawing isn't finished
  looks?: Record<string, { of: string; hair: string; wear: string }>  // what each kept drawing wears
  presentation: 'feminine' | 'masculine' | 'androgynous' | null
  skills: Record<string, number>
  unspent_skill_points: number
  unspent_attribute_points: number
  humanity: number
  chrome: string[]
  installments_owed: number
  repo_clock: number
  repo_actions: number
  repo_strikes: number
  throttled: string | null
  pending_repo: string | null
  bodiless: boolean
  awake_reached: boolean
  slipping_warned: boolean
  gone_too_far: boolean
}

export interface RedactedCharacter {
  name: string
  role: string
  health: number
  max_health: number
  armor: number
  conditions: string[]
}

export interface PendingRoll {
  player_id: string
  attribute: string
  skill: string
  difficulty: 'easy' | 'moderate' | 'hard' | 'extreme'
  reason: string
  dc: number
  name: string
  overclocks: { id: string; name: string; bonus_text: string }[]
}

export interface RollResult extends Omit<PendingRoll, 'overclocks'> {
  die_result: number
  attribute_mod: number
  skill_mod: number
  outcome: 'clean_success' | 'complication' | 'failure'
  overclock?: string
  overclock_bonus?: number
  first_die?: number
  second_die?: number
  humanity_loss?: number
}

export interface PhoneContact {
  name: string
  role: string
  trust: number
  unread: number
  // Approved portrait served by the game server (e.g. "character-art/mama-sato.jpg"), or null.
  portrait: string | null
}

export interface PhoneMessage {
  sender: string
  text: string
  turn: number
}

export interface Suggestion {
  id: string
  text: string
  skill: string | null
  attribute: string | null
  difficulty: PendingRoll['difficulty'] | null
  chance: number | null
  goal?: boolean
}

export interface StateView {
  type: 'state'
  session_id: string
  in_combat: boolean
  current_turn: string | null
  is_your_turn: boolean
  log: string[]
  images?: string[]
  // Pictures of the players in the story, oldest first; drawing: one is being made right now.
  moments?: Moment[]
  drawing?: boolean
  around?: string[]  // who is here, to show or give something to
  music?: Track
  ambience?: Ambience
  location: string | null
  // Approved art for the current place, served by the game server (e.g. "place-art/ikebe-low.jpg").
  location_art: string | null
  scene_mood: string | null
  active_objectives: string[]
  promises: { who: string; what: string; ago: number }[]
  // One whole night with a clock and an ending (narrator/episode.py).
  episode?: { title: string; clock: string; parts?: { label: string; by: string | null }[]; plan?: FloorPlanView | null; ending: { title: string; text: string } | null } | null
  // Players who started with nothing (narrator/climb.py).
  climb?: { name: string; rank: string; rung: number; of: number; shaky: boolean; bed: string }[]
  // Places the players own (narrator/own.py).
  room?: string[]  // what this player put into their own room (narrator/room.py)
  venues?: { owner: string; name: string; kind: string; district: string; regulars: string[] }[]
  // The current place's mood and newest mark (narrator/places.py).
  here: { place: string; mood: string; mark: string | null } | null
  // Pressure clocks the player can see (narrator/clocks.py): filled of size segments.
  pressure: { name: string; district: string; filled: number; size: number }[]
  // The district map (narrator/citymap.py): seven districts in diagram order, and Go's travel line for each.
  crime_scene?: (FloorPlanView & { title: string; found: string[] }) | null
  map?: { districts: MapDistrict[]; trains: boolean; caption: string }  // older servers send none
  clock?: { night: number; stretch: string }  // the night clock; older servers send none
  // Last night's recap panels (narrator/recap.py), from night 2 on; art and portrait are server-root paths.
  last_night?: { night: number; open: string[]; panels: RecapPanel[] } | null
  // Word on the street per district: the strongest good and bad thing said about the player (narrator/gossip.py).
  street: { district: string; good: string | null; bad: string | null }[]
  // Recurring people met in play (narrator/people.py), newest first.
  people: { name: string; who: string; what: string; place: string | null; ago: number }[]
  can_rate: boolean
  last_rating: { like: boolean; reason: RatingReason | null } | null
  checkin: boolean
  journal: { text: string; kind: string; turn: number; ago: number }[]
  characters: Record<string, CharacterSheet | RedactedCharacter>
  phone: { contacts: PhoneContact[]; threads: Record<string, PhoneMessage[]>; typing: string[] }
  pending_rolls: Record<string, PendingRoll>
  pending_chrome_offers: Record<string, string>
  speakers?: Record<string, 'female' | 'male'>  // whose voice is a woman's or a man's, by lower-case name
  sketching?: string | null  // what the portrait maker is doing now, for this player
  suggestions?: Suggestion[]
  answered?: number
  can_take_back?: boolean  // the last move was this player's, and no dice fell (server/takeback.py)
  hook?: string  // what is left open tonight, for the Leave screen
}

export interface ErrorMessage {
  type: 'error'
  message: string
}

export type ServerMessage = StateView | ErrorMessage

export function isErrorMessage(message: ServerMessage): message is ErrorMessage {
  return message.type === 'error'
}

export interface JoinMessage {
  type: 'join'
  character: {
    player_id: string
    name: string
    role: string
    lifepath: string
    aim?: string
    attributes?: Record<string, number>
    health?: number
    max_health?: number
    armor?: number
    conditions?: string[]
    inventory?: string[]
    skills?: Record<string, number>
    starting_chrome?: string
    presentation?: 'feminine' | 'masculine' | 'androgynous'
  }
}

export interface ActionMessage {
  type: 'action'
  text: string
  chip?: string
}

export interface RollInitiativeMessage {
  type: 'roll_initiative'
}

export interface RollMessage {
  type: 'roll'
  overclock?: string
}

export interface AcceptChromeMessage {
  type: 'accept_chrome'
}

export interface DeclineChromeMessage {
  type: 'decline_chrome'
}

export interface RemoveChromeMessage {
  type: 'remove_chrome'
  item: string
}

export interface AdvanceTurnMessage {
  type: 'advance_turn'
}

export interface EndCombatMessage {
  type: 'end_combat'
}

export interface ApproveCharacterMessage {
  type: 'approve_character'
  reference_photos?: string[]
}

export interface ChoosePortraitMessage {
  type: 'choose_portrait'
  path: string
}

// Hair or clothes from the character page; "" is as first drawn.
export interface RestyleMessage {
  type: 'restyle'
  hair?: string
  wear?: string
  from?: string  // the drawing they were looking at
}

export interface DrawFigureMessage {
  type: 'draw_figure'
  outfit?: string
}

export interface AllocateSkillPointsMessage {
  type: 'allocate_skill_points'
  skill: string
  amount: number
}

export interface AllocateAttributePointsMessage {
  type: 'allocate_attribute_points'
  attribute: string
  amount: number
}

export interface TextMessage {
  type: 'text'
  to: string
  text: string
}

export interface RateTurnMessage {
  type: "rate_turn"
  like: boolean
  reason?: RatingReason | null
}

export interface DismissCheckinMessage {
  type: "dismiss_checkin"
}

// narrator/ratings.py REASONS
export type RatingReason = "repeats" | "acted_for_me" | "dull" | "wrong_facts" | "too_long"

export interface ReadMessage {
  type: 'read'
  contact: string
}

// A loop served at the server's root; start and end are its seamless loop points, in seconds. rests: stops for a while now and then.
export type Track = { src: string; start: number; end: number; rests: boolean }

export type Ambience = "rain" | "sea" | "indoors" | "tunnel"

export type Moment = { path: string; place: string; night: number; who: string; with?: string; title?: string; line?: string; eyes?: boolean }

export interface PictureMessage {
  type: 'picture'
}

export type ClientMessage =
  | PictureMessage
  | JoinMessage
  | ActionMessage
  | RollInitiativeMessage
  | RollMessage
  | AdvanceTurnMessage
  | EndCombatMessage
  | ApproveCharacterMessage
  | ChoosePortraitMessage
  | DrawFigureMessage
  | RestyleMessage
  | AllocateSkillPointsMessage
  | AllocateAttributePointsMessage
  | AcceptChromeMessage
  | DeclineChromeMessage
  | RemoveChromeMessage
  | TextMessage
  | ReadMessage
  | RateTurnMessage
  | DismissCheckinMessage

export type RecapPanel = {
  n: number; place: string; caption: string; art: string | null; speaker: string | null; portrait: string | null
  text: string; action: string
}

// A room seen from above, in zones on a 12 x 8 board (narrator/episode.py plan).
export type FloorPlanView = {
  rooms: { name: string; x: number; y: number; w: number; h: number }[]
  people: { name: string; room: string }[]
  spots: { label: string; room: string; do: string; done: boolean }[]
}

export type MapSpot = { name: string; kind: "place" | "own" | "found"; here: boolean; go: string | null }

export type MapDistrict = {
  spots?: MapSpot[]  // its own streets; older servers send none
  blanks?: number
  name: string
  here: boolean
  mood: string
  clock: { filled: number; size: number } | null
  people: string[]
  places: string[]
  art: string | null
  go: string | null
}
