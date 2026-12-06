import React from 'react';
import { render, screen } from '@testing-library/react';

// CRA's Jest resolver predates React Router 7's package exports.
jest.mock('react-router-dom', () => ({ useMatch: jest.fn() }), { virtual: true });
const { useMatch } = require('react-router-dom');
const release = '20261206T200000Z-0123456789ab';
const savedVersion = process.env.REACT_APP_VERSION;
const savedRelease = process.env.REACT_APP_RELEASE_ID;
let Header;

beforeAll(() => {
  process.env.REACT_APP_VERSION = '0.1.0';
  process.env.REACT_APP_RELEASE_ID = release;
  Header = require('./Header').default;
});

afterAll(() => {
  if (savedVersion === undefined) delete process.env.REACT_APP_VERSION;
  else process.env.REACT_APP_VERSION = savedVersion;
  if (savedRelease === undefined) delete process.env.REACT_APP_RELEASE_ID;
  else process.env.REACT_APP_RELEASE_ID = savedRelease;
});

test('shows the build version in the blue header on the admin route', () => {
  useMatch.mockReturnValue({ pathname: '/admin' });
  render(<Header />);
  expect(useMatch).toHaveBeenCalledWith('/admin');
  expect(screen.getByTitle('Release ' + release)).toHaveTextContent('v0.1.0 \u00b7 0123456789ab');
});

test('keeps the normal header on other routes', () => {
  useMatch.mockReturnValue(null);
  render(<Header />);
  expect(screen.queryByTitle('Release ' + release)).not.toBeInTheDocument();
  expect(screen.getByText('Perspectives and Participation Study')).toBeInTheDocument();
});
