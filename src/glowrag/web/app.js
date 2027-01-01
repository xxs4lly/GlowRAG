const $ = (id) => document.getElementById(id);

const EXAMPLES = [
  "Matte foundation for oily skin under $20",
  "Waterproof eyeliner that won't smudge on hooded eyes",
  "Mascara for sensitive eyes",
  "Concealer that hides dark circles without creasing",
  "What is the best phone for gaming?",
];

/** Build an element. Strings become text nodes, so review text can never inject markup. */
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

const price = (value) => (value ? `$${value.toFixed(2)}` : "Price unknown");

function stars(rating) {
  const node = el("span", { className: "stars" }, "★".repeat(rating) + "☆".repeat(5 - rating));
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", `${rating} out of 5 stars`);
  return node;
}

const cite = (number) =>
  el("a", { className: "cite", href: `#review-${number}`, title: `Review ${number}` }, `${number}`);

function pickCard(pick, evidence) {
  const source = evidence[pick.quotes[0].review - 1];
  return el(
    "article",
    { className: "pick" },
    el("span", { className: "brandname" }, pick.brand ?? source.category),
    el("h2", { title: pick.product }, pick.product),
    ...pick.quotes.map((quote) => el("blockquote", {}, `“${quote.text}”`, cite(quote.review))),
    el(
      "div",
      { className: "facts" },
      el("b", {}, price(pick.price_usd)),
      el("span", {}, `${source.product_rating.toFixed(1)} ★ from ${source.product_reviews} reviews`),
    ),
  );
}

function reviewItem(review, number, used) {
  const skin = review.skin_types.length ? ` · mentions ${review.skin_types.join(", ")} skin` : "";
  return el(
    "li",
    { className: used ? "review" : "review unused", id: `review-${number}` },
    el("div", {}, el("span", { className: "cite" }, `${number}`)),
    el(
      "div",
      {},
      stars(review.rating),
      " ",
      el("b", {}, review.title),
      el("p", {}, review.text),
      el("small", {}, `${review.product} · ${review.reviewed_on}${skin}`),
    ),
  );
}

function render(answer) {
  if (answer.status === "no_evidence") {
    return [
      el(
        "div",
        { className: "empty" },
        el("strong", {}, answer.message),
        el("p", {}, "GlowRAG only answers from reviews. Try another question or relax a filter."),
      ),
    ];
  }
  const { category, max_price, skin_type } = answer.filters;
  const applied = [category, max_price && `up to ${price(max_price)}`, skin_type && `${skin_type} skin`];
  const used = new Set(answer.picks.flatMap((pick) => pick.quotes.map((quote) => quote.review)));
  return [
    el(
      "div",
      { className: "status" },
      el("strong", {}, answer.message),
      el("span", {}, `Filters: ${applied.filter(Boolean).join(", ") || "none"}`),
      el("span", {}, `Search ${answer.retrieval_ms} ms`),
      el("span", {}, `${answer.generator} ${(answer.generation_ms / 1000).toFixed(1)} s`),
    ),
    el("div", { className: "picks" }, ...answer.picks.map((p) => pickCard(p, answer.evidence))),
    el("h3", {}, "Reviews consulted"),
    el(
      "ol",
      { className: "reviews" },
      ...answer.evidence.map((r, i) => reviewItem(r, i + 1, used.has(i + 1))),
    ),
  ];
}

async function ask(question) {
  const button = document.querySelector("#ask button");
  button.disabled = true;
  button.textContent = "Reading…";
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        filters: {
          category: $("category").value || null,
          skin_type: $("skin").value || null,
          max_price: $("price").valueAsNumber || null,
        },
      }),
    });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(typeof body.detail === "string" ? body.detail : "That question is not valid.");
    }
    $("result").replaceChildren(...render(body));
  } catch (error) {
    $("result").replaceChildren(
      el("div", { className: "empty" }, el("strong", {}, "Could not answer"), el("p", {}, error.message)),
    );
  } finally {
    button.disabled = false;
    button.textContent = "Ask";
  }
}

$("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  ask($("question").value.trim());
});

$("examples").append(
  ...EXAMPLES.map((text) =>
    el("button", { type: "button", onclick: () => (($("question").value = text), ask(text)) }, text),
  ),
);

const response = await fetch("/api/options");
if (response.ok) {
  const options = await response.json();
  $("category").append(...options.categories.map((name) => el("option", { value: name }, name)));
  $("skin").append(...options.skin_types.map((name) => el("option", { value: name }, name)));
  $("corpus").textContent =
    `${options.reviews.toLocaleString("en")} reviews of ${options.products.toLocaleString("en")} products`;
} else {
  $("corpus").textContent = (await response.json()).detail;
}
