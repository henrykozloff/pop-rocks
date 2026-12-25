// The page never moves under a finger: whatever would make it longer or shorter waits for the press that is under way,
// so the click still lands on what was pressed
let press = Promise.resolve(),
  lift = () => {};
window.addEventListener("pointerdown", () => (press = new Promise((done) => (lift = done))), true);
for (const end of ["pointerup", "pointercancel"]) window.addEventListener(end, () => setTimeout(lift), true);

export const released = () => press;
