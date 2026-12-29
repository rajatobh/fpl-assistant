const LIMIT = 20;
let offset = 0;

const position = document.getElementById("position");
const maxPrice = document.getElementById("max-price");
const sortBy = document.getElementById("sort-by");
const order = document.getElementById("order");
const prev = document.getElementById("prev");
const next = document.getElementById("next");
const pageInfo = document.getElementById("page-info");

async function loadPlayers() {
  const params = new URLSearchParams({ limit: LIMIT, offset, sort_by: sortBy.value, order: order.value });
  if (position.value) params.set("position", position.value);
  if (maxPrice.value) params.set("max_price", maxPrice.value);

  const response = await fetch(`/players?${params}`);
  if (!response.ok) {
    pageInfo.textContent = "Could not load players";
    return;
  }
  const data = await response.json();

  const tbody = document.getElementById("players");
  tbody.innerHTML = "";
  for (const p of data.players) {
    const row = tbody.insertRow();
    for (const value of [p.name, p.team, p.position, `£${p.price}m`, p.points, p.form, p.value]) {
      row.insertCell().textContent = value;
    }
  }

  const last = Math.min(offset + LIMIT, data.total);
  pageInfo.textContent = data.total ? `${offset + 1}-${last} of ${data.total}` : "No players found";
  prev.disabled = offset === 0;
  next.disabled = last >= data.total;
}

for (const filter of [position, maxPrice, sortBy, order]) {
  filter.addEventListener("change", () => { offset = 0; loadPlayers(); });
}
prev.addEventListener("click", () => { offset -= LIMIT; loadPlayers(); });
next.addEventListener("click", () => { offset += LIMIT; loadPlayers(); });

loadPlayers();