import './styles/index.css';
import { loadAreas } from './core/loadAreas.ts';
import { start } from './core/start.tsx';

void start(document.getElementById('root')!, loadAreas());
