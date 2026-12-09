const chart = document.querySelector(".doughnut");
const slices = [...document.querySelectorAll(".legend [data-cents]")];
if (chart && slices.length) {
    const total = slices.reduce((sum, slice) => sum + Number(slice.dataset.cents), 0);
    let cumulative = 0;
    const stops = slices.map((slice) => {
        const start = cumulative / total * 100;
        cumulative += Number(slice.dataset.cents);
        const end = cumulative / total * 100;
        return `${slice.dataset.color} ${start}% ${end}%`;
    });
    chart.style.background = `conic-gradient(${stops.join(", ")})`;
}

document.querySelectorAll(".delete-form").forEach((form) => {
    form.addEventListener("submit", (event) => {
        if (!window.confirm("Delete this expense?")) {
            event.preventDefault();
        }
    });
});
