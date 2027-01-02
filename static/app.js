const LIMIT = 20;
let offset = 0;
const TEAM_COLORS = {
  "Arsenal": ["#EF0107", "#FFFFFF"],
  "Aston Villa": ["#670E36", "#95BFE5"],
  "Bournemouth": ["#DA291C", "#000000"],
  "Brentford": ["#E30613", "#FFFFFF"],
  "Brighton": ["#0057B8", "#FFFFFF"],
  "Chelsea": ["#034694", "#034694"],
  "Coventry City": ["#59CBE8", "#59CBE8"],
  "Crystal Palace": ["#1B458F", "#C4122E"],
  "Everton": ["#003399", "#FFFFFF"],
  "Fulham": ["#FFFFFF", "#000000"],
  "Hull City": ["#F18A01", "#000000"],
  "Ipswich Town": ["#0044A9", "#FFFFFF"],
  "Leeds": ["#FFFFFF", "#FFCD00"],
  "Liverpool": ["#C8102E", "#C8102E"],
  "Man City": ["#6CABDD", "#6CABDD"],
  "Man Utd": ["#DA291C", "#FBE122"],
  "Newcastle": ["#000000", "#FFFFFF"],
  "Nott'm Forest": ["#DD0000", "#FFFFFF"],
  "Spurs": ["#FFFFFF", "#132257"],
  "Sunderland": ["#EB172B", "#FFFFFF"]
};

const position = document.getElementById("position");
const maxPrice = document.getElementById("max-price");
const sortBy = document.getElementById("sort-by");
const order = document.getElementById("order");
const nameSearch = document.getElementById("name");
const watchlistOnly = document.getElementById("watchlist-only");
const prev = document.getElementById("prev");
const next = document.getElementById("next");
const pageInfo = document.getElementById("page-info");

async function loadPlayers() {
  const params = new URLSearchParams({ limit: LIMIT, offset, sort_by: sortBy.value, order: order.value });
  if (position.value) params.set("position", position.value);
  if (maxPrice.value) params.set("max_price", maxPrice.value);
  if (nameSearch.value.trim()) params.set("name", nameSearch.value.trim());
  if (watchlistOnly.checked) params.set("watchlist", "true");

  const response = await fetch(`/players?${params}`);
  if (!response.ok) {
    pageInfo.textContent = "Could not load players";
    return;
  }
  const data = await response.json();

  const tbody = document.getElementById("players");
  tbody.innerHTML = "";
  const sortedColumn = { price: 3, points: 4, form: 5, value: 6 }[sortBy.value];

    for (const p of data.players) {
    const row = tbody.insertRow();
    const values = [
      p.name, p.team, "", `£${p.price.toFixed(1)}m`,
      p.points, p.form.toFixed(1), p.value.toFixed(1)
    ];
    for (const value of values) {
      row.insertCell().textContent = value;
    }
    row.cells[sortedColumn].classList.add("sorted");

        // Watchlist star
    const star = document.createElement("button");
    star.className = "star";
    star.setAttribute("aria-label", `Save ${p.name} to watchlist`);
    const drawStar = () => {
      star.textContent = p.saved ? "★" : "☆";
      star.setAttribute("aria-pressed", p.saved);
    };
    drawStar();
    star.addEventListener("click", async () => {
      const response = await fetch(`/watchlist/${p.id}`, { method: p.saved ? "DELETE" : "POST" });
      if (!response.ok) return;
      p.saved = !p.saved;
      if (watchlistOnly.checked) loadPlayers();
      else drawStar();
    });
    row.cells[0].prepend(star);

    // Position badge
    const badge = document.createElement("span");
    badge.className = `badge ${p.position}`;
    badge.textContent = p.position;
    row.cells[2].append(badge);

    // Team kit dot
    const [first, second] = TEAM_COLORS[p.team] ?? ["#9DB3AA", "#9DB3AA"];
    const kit = document.createElement("span");
    kit.className = "kit";
    kit.style.background = `linear-gradient(90deg, ${first} 50%, ${second} 50%)`;
    row.cells[1].prepend(kit);

    // Next 5 fixtures
    const fixtureList = document.createElement("div");
    fixtureList.className = "fixtures";
    for (const { opponent, venue, difficulty } of p.fixtures) {
      const fixture = document.createElement("span");
      fixture.className = `fixture d${difficulty}`;
      fixture.textContent = `${opponent}\n(${venue})`;
      fixture.title = `Difficulty ${difficulty} of 5`;
      fixtureList.append(fixture);
    }
    row.insertCell().append(fixtureList);

    // Injury news
    if (p.status !== "a" && p.news) {
      const news = document.createElement("small");
      news.textContent = `⚠ ${p.news}`;
      row.cells[0].append(news);
    }
  }

  const last = Math.min(offset + LIMIT, data.total);
  pageInfo.textContent = data.total ? `${offset + 1}-${last} of ${data.total}` : "No players found";
  prev.disabled = offset === 0;
  next.disabled = last >= data.total;
}

for (const filter of [position, maxPrice, sortBy, order, watchlistOnly]) {
  filter.addEventListener("change", () => { offset = 0; loadPlayers(); });
}
prev.addEventListener("click", () => { offset -= LIMIT; loadPlayers(); });
next.addEventListener("click", () => { offset += LIMIT; loadPlayers(); });

let searchTimer;
nameSearch.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { offset = 0; loadPlayers(); }, 300);
});

loadPlayers();

// Chat
const chatForm = document.getElementById("chat-form");
const questionInput = document.getElementById("question");
const askButton = document.getElementById("ask");
const messages = document.getElementById("messages");
const suggestions = document.getElementById("suggestions");

function addMessage(text, type) {
  const message = document.createElement("p");
  message.className = `message ${type}`;
  message.textContent = text;
  messages.append(message);
  messages.scrollTop = messages.scrollHeight;
  return message;
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault(); // stops the page reloading
  const question = questionInput.value.trim();
  if (question.length < 3 || askButton.disabled) return;

  suggestions.hidden = true;
  addMessage(question, "user");
  const reply = addMessage("", "assistant");
  reply.innerHTML = '<span class="typing" role="img" aria-label="Thinking"><i></i><i></i><i></i></span>';
  questionInput.value = "";
  askButton.disabled = true;

try {
    const response = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question })
    });
    const data = await response.json();
    if (response.status === 429) reply.textContent = data.detail;
    else if (!response.ok) throw new Error(`Status ${response.status}`);
    else reply.textContent = data.answer;
  } catch (error) {
    console.error(error);
    reply.textContent = "Sorry, something went wrong. Please try again.";
  }

  askButton.disabled = false;
  messages.scrollTop = messages.scrollHeight;
});

for (const chip of document.querySelectorAll(".chip")) {
  chip.addEventListener("click", () => {
    questionInput.value = chip.textContent;
    chatForm.requestSubmit();
  });
}