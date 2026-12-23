import { config } from './config.js';

const frame = document.createElement('iframe');
frame.src = config.websiteUrl + 'extension-frame/';
document.body.append(frame);
