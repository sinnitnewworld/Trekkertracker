import '@trekker-tracker/ui/tokens.css';
import '@trekker-tracker/ui/styles.css';
import '../shared/styles.css';
import '../shared/fonts';
import { createRoot } from 'react-dom/client';
import { registerShell } from '../shared/sw';
import { startLanguages } from '../shared/i18n';
import { CheckpointApp } from './App';

startLanguages();
createRoot(document.getElementById('root')!).render(<CheckpointApp />);
registerShell();
