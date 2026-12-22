// The book is drawn with a fan of curved page edges and two fading ribbons.
export function illustration() {
  let lines = "";
  for (let i = 0; i < 25; i++) {
    const t = i / 24;
    lines += `<path d="M0 88 C90 85 114 ${32 + 80 * t} 195 ${78 + 21 * t} S310 ${151 - 80 * t} 399 ${86 - 14 * t} S510 ${36 + 94 * t} 640 88" stroke="url(#wave)" opacity=".35"/>`;
  }
  let pages = "";
  for (let i = 0; i < 16; i++) {
    const t = i / 15;
    pages += `<path d="M320 126 Q296 ${105 - 39 * t} ${242 + 23 * t} ${112 - 68 * t} L${236 + 23 * t} ${49 - 21 * t} Q292 ${42 - 20 * t} 320 ${72 - 3 * t}Z" fill="url(#paper)" stroke="#f4f7ff" stroke-width="0.9"/>`;
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 156">
    <defs>
      <linearGradient id="wave"><stop stop-color="#85ceff" stop-opacity="0"/><stop offset=".31" stop-color="#7bbaff"/><stop offset=".67" stop-color="#9168ff"/><stop offset="1" stop-color="#b9adff" stop-opacity="0"/></linearGradient>
      <linearGradient id="paper" x2=".96" y2=".44"><stop stop-color="#a4daff"/><stop offset=".6" stop-color="#729aff"/><stop offset="1" stop-color="#4054ec"/></linearGradient>
      <linearGradient id="cover" x2="1" y2=".4"><stop stop-color="#508aff"/><stop offset="1" stop-color="#243ad4"/></linearGradient>
      <radialGradient id="glow"><stop stop-color="#b9caff" stop-opacity=".6"/><stop offset="1" stop-color="#d0e4ff" stop-opacity="0"/></radialGradient>
      <path id="star" d="M0 -12 Q1.5 -1.5 11 0Q1.5 1.5 0 12Q-1.5 1.5 -11 0Q-1.5 -1.5 0 -12"/>
      <g id="half"><path d="M320 132Q291 111 239 118Q234 119 233 114L225 59Q225 56 229 56Q276 54 320 83Z" fill="url(#cover)"/>${pages}</g>
    </defs>
    <ellipse cx="320" cy="94" rx="184" ry="62" fill="url(#glow)"/>
    <g fill="none" stroke-width=".72">${lines}</g>
    <use href="#half"/><use href="#half" transform="translate(640) scale(-1 1)"/>
    <use href="#star" fill="#5465ff" transform="translate(322 26) scale(1.3)"/>
    <use href="#star" fill="#8d9aff" transform="translate(346 10) scale(.58)"/>
    <use href="#star" fill="#7491ff" transform="translate(432 48) scale(.68)"/>
    <use href="#star" fill="#69aeff" transform="translate(208 36) scale(.66)"/>
    <circle cx="175" cy="111" r="2" fill="#91baff"/><circle cx="460" cy="104" r="2.5" fill="#ada6ff"/>
  </svg>`;
}

const paths = {
  panel: "M4 3.5h16q1 0 1 2v13q0 2-2 2H5q-2 0-2-2v-13q0-2 1-2ZM9 4v16",
  plus: "M5 12h14M12 5v14",
  close: "M6 6l12 12M6 18L18 6",
  layers: "m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5",
  sliders: "M3 7h5m4 0h9M3 17h10m4 0h4M8 5v4h4V5zM13 15v4h4v-4z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6",
  upload: "M12 16V3m-5 5 5-5 5 5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
  clip: "m20 11-8 8a6 6 0 0 1-8-8l8-8a4 4 0 0 1 6 6l-8 8a2 2 0 0 1-3-3l8-8",
  right: "m9 6 6 6-6 6",
  down: "m6 9 6 6 6-6",
  up: "M12 20V4m-7 7 7-7 7 7",
  book: "M12 6q-4-3-10-1v14q5-2 10 1 5-3 10-1V5q-6-2-10 1v14",
  settings:
    "M10 2h4l.7 2.8 2.1 1.3 2.8-.8 2 3.4-2 2v2.6l2 2-2 3.4-2.8-.8-2.1 1.3L14 22h-4l-.7-2.8-2.1-1.3-2.8.8-2-3.4 2-2v-2.6l-2-2 2-3.4 2.8.8 2.1-1.3ZM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0Z",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 5 2.2Q12 12.5 12 14M12 17h.01",
  shield: "M12 2q5 3 9 3v6q0 7-9 11Q3 18 3 11V5q4 0 9-3ZM8 12l3 3 5-6",
  aim: "M21 12a9 9 0 1 1-9-9m5 9a5 5 0 1 1-5-5m0 5 6-6V3l3-2v3h2l-2 3h-3",
  date: "M4 5h16q1 0 1 2v13q0 1-1 1H4q-1 0-1-1V7q0-2 1-2ZM7 3v4m10-4v4M3 10h18M7 14h2m3 0h2m-7 3h2",
  list: "M9 6h12M9 12h12M9 18h12M2 5l2 2 2-3M2 11l2 2 2-3M2 17l2 2 2-3",
  diagonal: "M6 18 18 6M6 6h12v12",
  chat: "M4 16a9 9 0 1 1 4 4l-5 1Z",
  trash: "M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7",
  copy: "M8 8h13v13H8zM4 16H3V3h13v1",
  file: "M6 2h8l5 5v15H5V2zM14 2v6h5M9 12h6m-6 4h4",
};
export function icon(name) {
  return `<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
}
