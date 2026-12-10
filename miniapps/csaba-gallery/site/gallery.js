"use strict";

const photos = [
  { file: "alpine-stillness.jpg", title: "Alpine Stillness", category: "Nature", alt: "Turquoise alpine lake beneath rugged mountain peaks at dawn", tags: "dolomites water mountains" },
  { file: "concrete-and-light.jpg", title: "Concrete & Light", category: "Architecture", alt: "Sweeping concrete staircase in a sunlit modern museum", tags: "stairs brutalism interior" },
  { file: "riviera-gold.jpg", title: "Riviera Gold", category: "Travel", alt: "Colorful Italian coastal village and harbor in golden light", tags: "italy sea boats coast" },
  { file: "through-the-pines.jpg", title: "Through the Pines", category: "Nature", alt: "Morning light filtering through a misty evergreen forest", tags: "forest fog trees" },
  { file: "glass-rhythm.jpg", title: "Glass Rhythm", category: "Architecture", alt: "Repeating blue reflections across a modern glass facade", tags: "city skyscraper geometric windows" },
  { file: "tokyo-after-rain.jpg", title: "Tokyo After Rain", category: "Travel", alt: "Glowing city lights reflected on a narrow wet Tokyo lane", tags: "japan city neon night" },
  { file: "sandstone-tides.jpg", title: "Sandstone Tides", category: "Nature", alt: "Layered orange sandstone curving through a narrow canyon", tags: "desert rocks canyon" },
  { file: "courtyard-of-arches.jpg", title: "Courtyard of Arches", category: "Architecture", alt: "Symmetrical Moorish arches and intricate courtyard tilework", tags: "historic courtyard mosaic" },
  { file: "above-cappadocia.jpg", title: "Above Cappadocia", category: "Travel", alt: "A balloon floating above a rocky valley at sunrise", tags: "turkey balloon sunrise valley" }
];

const localPreview = location.protocol === "file:" ||
  ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
const imageBase = localPreview
  ? "images/"
  : "https://g9csabaimg37eb5096c6.blob.core.windows.net/images/";

const gallery = document.querySelector("#gallery");
const search = document.querySelector("#search");
const count = document.querySelector("#count");
const empty = document.querySelector("#empty");
const filters = [...document.querySelectorAll("[data-category]")];
const preview = document.querySelector("#preview");
const previewImage = document.querySelector("#preview-image");
const previewTitle = document.querySelector("#preview-title");
const previewCategory = document.querySelector("#preview-category");
const previewCount = document.querySelector("#preview-count");
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");

let category = "All";
let matches = photos;
let current = 0;

document.querySelector("#hero-image").src = imageBase + photos[0].file;

function showPhoto(index) {
  current = (index + matches.length) % matches.length;
  const photo = matches[current];
  previewImage.src = imageBase + photo.file;
  previewImage.alt = photo.alt;
  previewTitle.textContent = photo.title;
  previewCategory.textContent = photo.category;
  previewCount.textContent = `${current + 1} / ${matches.length}`;
  previous.disabled = next.disabled = matches.length === 1;
}

function makeCard(photo, index) {
  const card = document.createElement("button");
  card.className = "photo";
  card.type = "button";
  card.setAttribute("aria-label", `Preview ${photo.title}, ${photo.category}`);

  const image = new Image();
  image.src = imageBase + photo.file;
  image.alt = photo.alt;
  image.loading = "lazy";
  image.decoding = "async";

  const caption = document.createElement("span");
  caption.className = "photo-caption";
  const title = document.createElement("strong");
  title.textContent = photo.title;
  const label = document.createElement("small");
  label.textContent = photo.category;
  caption.append(title, label);
  const expand = document.createElement("span");
  expand.className = "expand";
  expand.setAttribute("aria-hidden", "true");
  expand.textContent = "↗";
  card.append(image, caption, expand);
  card.addEventListener("click", () => {
    showPhoto(index);
    preview.showModal();
  });
  return card;
}

function render() {
  const terms = search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
  matches = photos.filter(photo => {
    const text = `${photo.title} ${photo.category} ${photo.alt} ${photo.tags}`.toLowerCase();
    return (category === "All" || photo.category === category) &&
      terms.every(term => text.includes(term));
  });
  gallery.replaceChildren(...matches.map(makeCard));
  count.textContent = `${matches.length} ${matches.length === 1 ? "photo" : "photos"}`;
  empty.hidden = matches.length > 0;
}

search.addEventListener("input", render);
filters.forEach(button => button.addEventListener("click", () => {
  category = button.dataset.category;
  filters.forEach(filter => filter.setAttribute("aria-pressed", String(filter === button)));
  render();
}));

document.querySelector("#close-preview").addEventListener("click", () => preview.close());
previous.addEventListener("click", () => showPhoto(current - 1));
next.addEventListener("click", () => showPhoto(current + 1));
preview.addEventListener("keydown", event => {
  if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
    event.preventDefault();
    showPhoto(current + (event.key === "ArrowLeft" ? -1 : 1));
  }
});

render();
