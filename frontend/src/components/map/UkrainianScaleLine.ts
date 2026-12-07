import ScaleLine from 'ol/control/ScaleLine';
import type MapEvent from 'ol/MapEvent';

export default class UkrainianScaleLine extends ScaleLine {
  override render(event: MapEvent) {
    super.render(event);
    const label = this.element?.querySelector('.ol-scale-line-inner');
    if (label?.textContent) label.textContent = label.textContent.replace(/\bkm\b/g, 'км').replace(/\bm\b/g, 'м');
  }
}
