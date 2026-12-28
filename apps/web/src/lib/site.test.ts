import { describe, expect, it } from 'vitest';
import { apiUrl, withBase } from './site';

describe('where the site lives', () => {
  it('keeps links working when the site sits under a sub-path', () => {
    expect(withBase('/arena', '/Parley-AI-Agents')).toBe('/Parley-AI-Agents/arena');
    expect(withBase('/', '/Parley-AI-Agents/')).toBe('/Parley-AI-Agents/');
    expect(withBase('/logo.svg', '/')).toBe('/logo.svg');
  });

  it('never guesses a server for a public build', () => {
    expect(apiUrl(undefined, false)).toBe('');
    expect(apiUrl(undefined, true)).toBe('http://127.0.0.1:8000');
    expect(apiUrl('https://api.example.com', false)).toBe('https://api.example.com');
  });
});
