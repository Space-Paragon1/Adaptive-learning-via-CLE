import { runTests } from '../lib/browserRunner';

const sumTests = [
  { input: [1, 2], expected: 3 },
  { input: [-1, 5], expected: 4 },
  { input: [0, 0], expected: 0 },
];

describe('runTests', () => {
  it('passes a correct solution', () => {
    const r = runTests({ code: 'function sum(a, b) { return a + b; }', entry: 'sum', kind: 'function', tests: sumTests });
    expect(r.passed).toBe(3);
    expect(r.errorKind).toBeNull();
  });

  it('supports const arrow functions', () => {
    const r = runTests({ code: 'const sum = (a, b) => a + b;', entry: 'sum', kind: 'function', tests: sumTests });
    expect(r.passed).toBe(3);
  });

  it('reports wrong answers', () => {
    const r = runTests({ code: 'function sum(a, b) { return a - b; }', entry: 'sum', kind: 'function', tests: sumTests });
    expect(r.passed).toBe(1);
    expect(r.errorKind).toBe('wrong');
    expect(r.outcomes[0]).toEqual({ pass: false, got: '-1' });
  });

  it('classifies syntax errors as compile errors', () => {
    const r = runTests({ code: 'function sum(a, b) { return a +', entry: 'sum', kind: 'function', tests: sumTests });
    expect(r.errorKind).toBe('compile');
    expect(r.fatal).toMatch(/SyntaxError/);
  });

  it('classifies thrown errors as runtime errors', () => {
    const r = runTests({ code: 'function sum(a) { return a.b.c; }', entry: 'sum', kind: 'function', tests: sumTests });
    expect(r.errorKind).toBe('runtime');
    expect(r.outcomes[0].error).toMatch(/TypeError/);
  });

  it('reports a missing function', () => {
    const r = runTests({ code: 'function add(a, b) { return a + b; }', entry: 'sum', kind: 'function', tests: sumTests });
    expect(r.errorKind).toBe('runtime');
    expect(r.outcomes[0].error).toMatch(/sum is not defined/);
  });

  it('grades a stack class', () => {
    const code = 'class Stack { constructor(){this.a=[]} push(v){this.a.push(v)} pop(){return this.a.pop()} peek(){return this.a[this.a.length-1]} }';
    const r = runTests({
      code, entry: 'Stack', kind: 'stack',
      tests: [{ input: ['push:1', 'push:2', 'peek', 'pop', 'peek'], expected: [null, null, 2, 2, 1] }],
    });
    expect(r.passed).toBe(1);
  });

  it('does not mutate the test inputs', () => {
    const tests = [{ input: [[3, 1, 2]], expected: [1, 2, 3] }];
    runTests({ code: 'function s(a){ return a.sort(); }', entry: 's', kind: 'function', tests });
    expect(tests[0].input).toEqual([[3, 1, 2]]);
  });

  it('rejects an invalid entry name', () => {
    const r = runTests({ code: '', entry: 'x; alert(1)', kind: 'function', tests: sumTests });
    expect(r.fatal).toBe('Invalid entry name');
  });

  it('is self-contained so it can run from its source text', () => {
    const rebuilt = new Function(`return (${runTests.toString()})`)();
    const r = rebuilt({ code: 'function sum(a, b) { return a + b; }', entry: 'sum', kind: 'function', tests: sumTests });
    expect(r.passed).toBe(3);
  });
});
