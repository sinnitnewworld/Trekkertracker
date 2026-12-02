// Entry for the browser bundle used by the design-system page: exposes window.TT.
import * as components from './components';
(window as unknown as { TT: typeof components }).TT = components;
