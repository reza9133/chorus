import { initLayout } from '../layout.js';
import { $ } from '../util.js';
import { mountPlayer } from '../player.js';

initLayout({ page: 'demo' });
mountPlayer({ video: $('#v'), play: $('#play'), list: $('#chapters'), download: $('#dl') });
