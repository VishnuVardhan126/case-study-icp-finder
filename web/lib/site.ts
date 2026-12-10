// Site-wide settings. The footer links are filled in once the owner gives them;
// an empty link is simply not shown.
export const SITE = {
  name: "ICP Finder",
  author: "Vishnu Vardhan",
  repo: "https://github.com/VishnuVardhan126/case-study-icp-finder",
  links: {
    github: "https://github.com/VishnuVardhan126",
    linkedin: "https://www.linkedin.com/in/vishnu-vardhan-638b13259",
    portfolio: "", // not given yet: hidden while empty
  },
  // The model the key check (and later the analysis) uses.
  geminiModel: process.env.NEXT_PUBLIC_GEMINI_MODEL || "gemini-3.5-flash-lite",
};

export const KEY_STORAGE = "icp.geminiKey"; // sessionStorage: gone when the tab closes
