// Shared by every drawing on the page.
// Whole km that always add up: round the total and the part held back, then subtract.
const wholeKm = (total, held) => {
  const heldKm = Math.round(held);
  return { held: heldKm, safe: Math.round(total) - heldKm };
};
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
