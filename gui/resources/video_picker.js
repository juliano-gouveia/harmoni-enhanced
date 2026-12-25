// Runs on YouTube pages inside HARMONI's video picker.
// Adds a "Use this video" button to every search result, and one to the page of an opened video.
// A click navigates to PICK_URL, which the app catches before anything is loaded.
(() => {
  const PICK_URL = "https://www.youtube.com/harmoni-use?v=";
  const CARDS = "ytd-video-renderer, ytd-compact-video-renderer, yt-lockup-view-model";
  const ADS = "ytd-ad-slot-renderer, ytd-in-feed-ad-layout-renderer";
  const BUTTON = "harmoni-use-video";

  const videoId = (href) => {
    const url = new URL(href, location.href);
    return url.pathname === "/watch" ? url.searchParams.get("v") : null;
  };

  // YouTube reuses result elements for new searches, so the id is read when the button is clicked.
  const cardVideoId = (card) => {
    const link = card.querySelector('a[href*="/watch?"]');
    return link && videoId(link.href);
  };

  const makeButton = (getId, styles) => {
    const button = document.createElement("button");
    button.className = BUTTON;
    button.textContent = "Use this video";
    Object.assign(button.style, {
      background: "#1f75e5", color: "#fff", border: "0", borderRadius: "18px", padding: "9px 18px",
      font: "600 14px Roboto, Arial, sans-serif", cursor: "pointer",
    }, styles);
    button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      const id = getId();
      if (id) location.href = PICK_URL + encodeURIComponent(id);
    }, true);
    return button;
  };

  const update = () => {
    for (const card of document.querySelectorAll(CARDS)) {
      const button = card.querySelector("." + BUTTON);
      if (!cardVideoId(card) || card.closest(ADS)) {
        button?.remove();
      } else if (!button) {
        const added = makeButton(() => cardVideoId(card), { alignSelf: "flex-start", margin: "10px 0" });
        const title = card.querySelector(".text-wrapper > #meta");
        if (title) title.after(added); else card.append(added);
      }
    }

    const open = document.querySelector(`body > .${BUTTON}`);
    const watching = Boolean(videoId(location.href));
    if (watching && !open) {
      document.body.append(makeButton(() => videoId(location.href), {
        position: "fixed", right: "24px", bottom: "24px", zIndex: "9999", padding: "14px 26px",
        boxShadow: "0 4px 16px rgba(0, 0, 0, .5)",
      }));
    } else if (!watching) {
      open?.remove();
    }
  };

  update();
  setInterval(update, 400);
})();
