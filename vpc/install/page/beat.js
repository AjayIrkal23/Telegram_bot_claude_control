// The sign of life of contracts 28.5. It reads nothing of the answer; the page itself checks answers.
const beat = () => fetch('/api/state', { cache: 'no-store' }).catch(() => {});
setInterval(beat, 10000);
