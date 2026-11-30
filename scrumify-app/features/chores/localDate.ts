// The browser's local date as YYYY-MM-DD
// Sent to DJANGO with requests, since the server's date may be different in another time zone
export function localDate(now = new Date()) {
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}
