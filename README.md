# Lodgix Universal Property Scraper

A comprehensive web scraping solution designed to extract property data from Lodgix-powered websites using multiple extraction methods including API interception and HTML parsing.

## Features

- **Universal Scraping**: Works across multiple Lodgix-powered websites
- **Dual Extraction Methods**: API endpoint detection with HTML parsing fallback
- **Modern Web Interface**: Beautiful, responsive UI built with Vue.js and Tailwind CSS
- **Real-time Progress Tracking**: Live progress updates during scraping operations
- **Comprehensive Data Extraction**: Property addresses, details, images, amenities, and more
- **Export Functionality**: Download results in JSON format
- **Pattern Detection**: Automatic detection of common Lodgix data patterns

## Installation

### Prerequisites

- Python 3.8 or higher
- Chrome browser (for Selenium)
- ChromeDriver (automatically managed by Selenium)

### Setup

1. Clone or download the project files
2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Run the application:
```bash
python app.py
```

4. Open your browser and navigate to `http://localhost:5001`

## Usage

### Web Interface

1. **Load Sample Sites**: Click "Load Sample Sites" to populate the URL field with test sites
2. **Add Custom URLs**: Enter property URLs (one per line) in the text area
3. **Start Scraping**: Click "Start Scraping" to begin the extraction process
4. **Monitor Progress**: Watch real-time progress updates
5. **View Results**: Review extracted data in the results table
6. **Download Data**: Export results as JSON file

### API Endpoints

- `POST /api/scrape` - Start scraping operation
- `GET /api/progress/<task_id>` - Get scraping progress
- `GET /api/results/<task_id>` - Get scraping results
- `GET /api/download/<task_id>` - Download results as JSON
- `GET /api/sites` - Get sample site list

## Data Structure

The scraper extracts data into a standardized format matching the `PermitListingData` structure:

```python
{
    "SourceKey": {
        "WebsiteDomain": "example.com",
        "OtherId": "property_id"
    },
    "ParseStatus": "Success",
    "Title": "Property Title",
    "Description": "Property Description",
    "PropertyType": "House/Condo/etc",
    "Sleeps": 6,
    "Bathrooms": 2.5,
    "Bedrooms": 3,
    "Beds": 4,
    "SqFt": 1500,
    "City": "City Name",
    "StateCode": "ST",
    "FullAddress": "123 Main St, City, ST 12345",
    "LatLon": {
        "Latitude": 40.7128,
        "Longitude": -74.0060
    },
    "AllowsPets": true,
    "PetPolicy": "Pets Allowed",
    "ThumbnailImageUrl": "https://example.com/image.jpg",
    "AllImages": {
        "CategoryName": "All Images",
        "Images": [...]
    },
    "Ammenities": [...],
    "Rooms": [...],
    "HouseRules": [...]
}
```

## Extraction Methods

### Primary: API Interception
- Scans page source for API endpoints
- Attempts to extract data from JSON responses
- Handles various Lodgix API patterns

### Fallback: HTML Parsing
- Uses Selenium WebDriver for dynamic content
- Parses HTML for property data
- Extracts structured data from DOM elements

## Supported Sites

The scraper is designed to work with Lodgix-powered websites including:

- 13acrestribe.com
- acadiacornerstonerealestate.com
- agreatstay.com
- allseasons3a.com
- alohanarentals.com
- And 80+ more sites from the provided list

## Technical Details

### Architecture
- **Backend**: Flask web framework
- **Frontend**: Vue.js 3 with Tailwind CSS
- **Scraping**: Requests + Selenium WebDriver
- **Data Models**: Python dataclasses with JSON serialization

### Key Components
- `LodgixScraper`: Main scraping engine
- `PermitListingData`: Data structure definitions
- Web interface for user interaction
- Progress tracking and result management

## Configuration

The scraper automatically detects the best extraction method for each site. No manual configuration is required.

## Error Handling

- Graceful fallback from API to HTML parsing
- Comprehensive error logging
- User-friendly error messages
- Progress tracking even with failures

## Performance

- Concurrent processing capabilities
- Efficient pattern matching
- Minimal resource usage
- Fast response times

## Browser Compatibility

- Chrome (recommended)
- Firefox (with geckodriver)
- Edge (with edgedriver)

## Troubleshooting

### Common Issues

1. **Chrome Driver Issues**: Ensure Chrome is installed and up to date
2. **Network Timeouts**: Check internet connection and site availability
3. **Memory Issues**: Reduce batch size for large scraping operations

### Debug Mode

Run with debug logging:
```bash
export FLASK_DEBUG=1
python app.py
```

## License

This project is developed for Lodgix property scraping requirements.

## Support

For technical support or questions about the scraping system, please refer to the project documentation or contact the development team.
