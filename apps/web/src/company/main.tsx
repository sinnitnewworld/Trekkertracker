import '@trekker-tracker/ui/tokens.css';
import '@trekker-tracker/ui/styles.css';
import '../shared/styles.css';
import { createRoot } from 'react-dom/client';
import { registerShell } from '../shared/sw';
import { CompanyApp } from './App';

createRoot(document.getElementById('root')!).render(<CompanyApp />);
registerShell();
