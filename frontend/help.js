// La ventana "Qué puede hacer". Los ejemplos están en index.html; las rutinas
// llegan del servidor con los datos de la PC, así que siempre son las de ahora.

const help = document.getElementById('help');
let shownRoutines = null;

document.getElementById('open-help').addEventListener('click', () => {
    help.showModal();
    help.querySelector('.body').scrollTop = 0;
});
document.getElementById('close-help').addEventListener('click', () => help.close());
// Un clic en el fondo, fuera de la ventana, también la cierra.
help.addEventListener('mousedown', (e) => {
    const box = help.getBoundingClientRect();
    const inside = e.clientX >= box.left && e.clientX <= box.right && e.clientY >= box.top && e.clientY <= box.bottom;
    if (e.target === help && !inside) help.close();
});

function showRoutines(routines) {
    const now = JSON.stringify(routines);
    if (now === shownRoutines) return;
    shownRoutines = now;
    document.getElementById('my-routines').replaceChildren(...routines.flatMap(({ name, does }) => {
        const dt = document.createElement('dt'), dd = document.createElement('dd');
        dt.textContent = `"Alfred, ${name}"`;
        dd.textContent = does[0].toUpperCase() + does.slice(1);
        return [dt, dd];
    }));
    document.getElementById('no-routines').hidden = routines.length > 0;
}
