// Correr con: node tests/test_wake.js
const assert = require('node:assert');
const { classify, bestVersion } = require('../frontend/wake.js');

const cases = [
    ['Alfred, qué hora es', false, 'ask'],
    ['¿Qué hora es, Alfred?', false, 'ask'],
    ['decime Alfred cuántos planetas hay', false, 'ask'],
    ['Alfred', false, 'call'],
    ['Hey, Alfred.', false, 'call'],
    ['Hola Alfret', true, 'call'],
    ['Alfredo', false, 'call'],
    ['Alfredo qué hora es', false, 'ask'],
    ['al fred qué hora es', false, 'ask'],
    ['Okay el fred me escuchas', false, 'ask'],
    ['ayer hablé con Alfredo', false, 'ignore'],
    ['Jarvis, qué hora es', false, 'ignore'],
    ['mañana tengo que ir al médico', false, 'ignore'],
    ['hay que servir la comida', false, 'ignore'],
    ['compré garbanzos y nervios de acero', false, 'ignore'],
    ['y cuál es el más grande', true, 'ask'],
];
for (const [text, attentive, expected] of cases) {
    assert.strictEqual(classify(text, attentive), expected, text);
}
assert.strictEqual(bestVersion(['al frente qué hora es', 'alfred qué hora es']), 'alfred qué hora es');
assert.strictEqual(bestVersion(['hola mamá', 'ola mamá']), 'hola mamá');
assert.strictEqual(bestVersion([]), '');
console.log(`wake: ${cases.length} casos bien`);
