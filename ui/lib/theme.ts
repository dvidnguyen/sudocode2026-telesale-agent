// Where the light / dark choice is kept in the browser.
export const THEME_KEY = "theme"

// Runs before first paint, so a dark choice does not flash light.
export const THEME_SCRIPT = `try{if(localStorage.getItem("${THEME_KEY}")==="dark")document.documentElement.classList.add("dark")}catch(e){}`
