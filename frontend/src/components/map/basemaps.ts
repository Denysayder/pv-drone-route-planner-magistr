import OSM from 'ol/source/OSM';
import XYZ from 'ol/source/XYZ';

const defaultSatelliteUrl = 'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
const defaultAttribution = 'Джерело: <a href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9" target="_blank" rel="noopener noreferrer">Esri</a>, Vantor, Earthstar Geographics, та спільнота користувачів ГІС';

// Each map owns its sources; both editors and route viewers use the same defaults.
export function createBasemaps() {
  const customUrl = import.meta.env.VITE_SATELLITE_URL?.trim();
  return {
    street: new OSM({attributions: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">Учасники OpenStreetMap</a>'}),
    satellite: new XYZ({
      url: customUrl || defaultSatelliteUrl,
      attributions: customUrl ? import.meta.env.VITE_SATELLITE_ATTRIBUTION || '' : defaultAttribution,
      attributionsCollapsible: false,
      ...(customUrl ? {} : {maxZoom: 23}),
      crossOrigin: 'anonymous',
    }),
  };
}
