export function percent(p) {
  return `${Math.round(p * 100)}%`;
}

export function capitalize(word) {
  return word.charAt(0).toUpperCase() + word.slice(1);
}
