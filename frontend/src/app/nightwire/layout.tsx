import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Nightwire",
  description: "A cyberpunk tabletop RPG with an AI game master.",
};

// On a slow line the page shows long before its code runs, and a returning player looked at an empty sign-in form for ten
// seconds (slow phone test 2027-01-02). This runs before the first paint (Next guide: preventing flash before hydration).
const BACK = `try{var s=JSON.parse(localStorage.getItem("nightwire-last-game")),g=new URLSearchParams(location.search).get("game");if(s&&s.made&&(!g||g.trim().toLowerCase()===s.session))document.documentElement.dataset.nwBack="1"}catch(e){}`;

export default function NightwireLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <script dangerouslySetInnerHTML={{ __html: BACK }} />
      {children}
    </>
  );
}
