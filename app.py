from flask import Flask, request, jsonify, send_file
import requests
import json
import re
import time
import threading
from datetime import datetime
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import List, Optional, Dict, Any
from urllib.parse import urljoin, urlparse
import logging
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

app = Flask(__name__)
app.config['SECRET_KEY'] = 'lodgix_scraper_2024'

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class LocationAccuracy(Enum):
    Unknown = "Unknown"
    Approx = "Approx"
    Specific = "Specific"

class ParseStatus(Enum):
    Success = "Success"
    Error = "Error"

@dataclass(frozen=True)
class SourceKey:
    WebsiteDomain: str
    OtherId: str

@dataclass
class LatLong:
    Latitude: float
    Longitude: float

@dataclass
class ImageData:
    Url: str
    AltText: str

@dataclass
class ImageGroup:
    CategoryId: Optional[str] = None
    CategoryName: str = ""
    Images: List[ImageData] = field(default_factory=list)
    Highlights: List[str] = field(default_factory=list)

@dataclass
class Ammenity:
    Title: Optional[str] = None
    Available: Optional[bool] = None
    Subtitle: Optional[str] = None

@dataclass
class AmmenitiesGroup:
    Category: Optional[str] = None
    Values: Optional[List[Ammenity]] = None

@dataclass
class HouseRule:
    icon: str
    title: str
    text: str

@dataclass
class BathroomAmenity:
    amenityId: str
    name: str
    quantity: Optional[int] = None

@dataclass
class RoomImage:
    listOrder: Optional[int] = None
    url: str = ""

@dataclass
class RoomAmenity:
    amenityId: str
    name: str
    quantity: Optional[int] = None

@dataclass
class SleepingPlace:
    amenityId: str
    name: str
    quantity: Optional[int] = None

@dataclass
class Thumbnail:
    id: str
    url: str

@dataclass
class Room:
    bathroomAmenities: List[BathroomAmenity] = field(default_factory=list)
    id: str = ""
    images: List[RoomImage] = field(default_factory=list)
    kind: str = ""
    listOrder: Optional[int] = None
    maxOccupancy: Optional[int] = None
    name: str = ""
    roomAmenities: List[RoomAmenity] = field(default_factory=list)
    sleepingPlaces: List[SleepingPlace] = field(default_factory=list)
    thumbnail: Optional[Thumbnail] = None

@dataclass
class PermitListingData:
    SourceKey: SourceKey
    ParseStatus: ParseStatus
    ListingCreated: Optional[datetime] = None
    Title: str = ""
    Description: Optional[str] = None
    PropertyType: Optional[str] = None
    MonthsHosting: Optional[int] = None
    Sleeps: Optional[int] = None
    Bathrooms: Optional[float] = None
    Bedrooms: Optional[int] = None
    Beds: Optional[int] = None
    SqFt: Optional[int] = None
    City: Optional[str] = None
    StateCode: Optional[str] = None
    LocationAccuracy: Optional[LocationAccuracy] = None
    NumRatings: Optional[int] = None
    AverageRating: Optional[float] = None
    FullAddress: Optional[str] = None
    LatLon: Optional[LatLong] = None
    HasPool: Optional[bool] = None
    HasSki: Optional[bool] = None
    Waterfront: Optional[bool] = None
    HasFire: Optional[bool] = None
    AllowsPets: Optional[bool] = None
    PoolType: Optional[str] = None
    PetPolicy: Optional[str] = None
    PermitId: Optional[str] = None
    ThumbnailImageUrl: Optional[str] = None
    Rooms: List[Room] = field(default_factory=list)
    Ammenities: List[AmmenitiesGroup] = field(default_factory=list)
    AllImages: ImageGroup = field(default_factory=ImageGroup)
    HouseRules: List[HouseRule] = field(default_factory=list)

class LodgixScraper:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        self.driver = None
        self.setup_selenium()
        
    def setup_selenium(self):
        chrome_options = Options()
        chrome_options.add_argument('--headless')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--window-size=1920,1080')
        try:
            self.driver = webdriver.Chrome(options=chrome_options)
        except Exception as e:
            logger.warning(f"Chrome driver not available: {e}")
            self.driver = None

    def extract_domain(self, url):
        return urlparse(url).netloc

    def find_api_endpoints(self, url):
        try:
            response = self.session.get(url, timeout=10)
            content = response.text
            
            api_patterns = [
                r'https?://[^"\']*api[^"\']*\.json',
                r'https?://[^"\']*lodgix[^"\']*\.json',
                r'https?://[^"\']*properties[^"\']*\.json',
                r'https?://[^"\']*listings[^"\']*\.json',
                r'https?://[^"\']*units[^"\']*\.json',
                r'https?://[^"\']*rentals[^"\']*\.json'
            ]
            
            endpoints = []
            for pattern in api_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                endpoints.extend(matches)
            
            return list(set(endpoints))
        except Exception as e:
            logger.error(f"Error finding API endpoints: {e}")
            return []

    def scrape_via_api(self, url, property_id=None):
        try:
            api_endpoints = self.find_api_endpoints(url)
            
            for endpoint in api_endpoints:
                try:
                    response = self.session.get(endpoint, timeout=10)
                    if response.status_code == 200:
                        data = response.json()
                        return self.parse_api_data(data, url, property_id)
                except Exception as e:
                    continue
            
            return None
        except Exception as e:
            logger.error(f"API scraping failed: {e}")
            return None

    def scrape_via_selenium(self, url, property_id=None):
        if not self.driver:
            return None
            
        try:
            self.driver.get(url)
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Wait for dynamic content to load
            time.sleep(3)
            
            # Try to find and click "View Details" or similar buttons
            try:
                view_buttons = self.driver.find_elements(By.XPATH, "//a[contains(text(), 'View') or contains(text(), 'Details') or contains(text(), 'More')]")
                for button in view_buttons[:3]:  # Try first 3 buttons
                    try:
                        self.driver.execute_script("arguments[0].click();", button)
                        time.sleep(2)
                        break
                    except:
                        continue
            except:
                pass
            
            # Try to scroll to load more content
            try:
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
            except:
                pass
            
            page_source = self.driver.page_source
            return self.parse_html_data(page_source, url, property_id)
        except Exception as e:
            logger.error(f"Selenium scraping failed: {e}")
            return None

    def parse_api_data(self, data, url, property_id=None):
        try:
            domain = self.extract_domain(url)
            
            if isinstance(data, list) and len(data) > 0:
                data = data[0]
            
            listing_data = PermitListingData(
                SourceKey=SourceKey(domain, property_id or "unknown"),
                ParseStatus=ParseStatus.Success,
                ListingCreated=datetime.now()
            )
            
            if isinstance(data, dict):
                listing_data.Title = data.get('title', data.get('name', data.get('propertyName', '')))
                listing_data.Description = data.get('description', data.get('summary', ''))
                listing_data.PropertyType = data.get('propertyType', data.get('type', ''))
                listing_data.Sleeps = data.get('sleeps', data.get('maxOccupancy', data.get('guests', None)))
                listing_data.Bathrooms = data.get('bathrooms', data.get('bathroomCount', None))
                listing_data.Bedrooms = data.get('bedrooms', data.get('bedroomCount', None))
                listing_data.Beds = data.get('beds', data.get('bedCount', None))
                listing_data.SqFt = data.get('sqFt', data.get('squareFeet', data.get('area', None)))
                listing_data.City = data.get('city', data.get('location', {}).get('city', ''))
                listing_data.StateCode = data.get('state', data.get('location', {}).get('state', ''))
                listing_data.FullAddress = data.get('address', data.get('fullAddress', ''))
                listing_data.NumRatings = data.get('numRatings', data.get('reviewCount', None))
                listing_data.AverageRating = data.get('averageRating', data.get('rating', None))
                listing_data.AllowsPets = data.get('allowsPets', data.get('petFriendly', None))
                listing_data.PetPolicy = data.get('petPolicy', '')
                listing_data.ThumbnailImageUrl = data.get('thumbnailImageUrl', data.get('image', ''))
                
                if 'latitude' in data and 'longitude' in data:
                    listing_data.LatLon = LatLong(
                        Latitude=float(data['latitude']),
                        Longitude=float(data['longitude'])
                    )
                    listing_data.LocationAccuracy = LocationAccuracy.Specific
                elif 'location' in data and isinstance(data['location'], dict):
                    lat = data['location'].get('latitude')
                    lng = data['location'].get('longitude')
                    if lat and lng:
                        listing_data.LatLon = LatLong(
                            Latitude=float(lat),
                            Longitude=float(lng)
                        )
                        listing_data.LocationAccuracy = LocationAccuracy.Specific
                
                if 'images' in data and isinstance(data['images'], list):
                    images = []
                    for img in data['images']:
                        if isinstance(img, str):
                            images.append(ImageData(Url=img, AltText=""))
                        elif isinstance(img, dict):
                            images.append(ImageData(
                                Url=img.get('url', img.get('src', '')),
                                AltText=img.get('alt', img.get('altText', ''))
                            ))
                    listing_data.AllImages = ImageGroup(
                        CategoryName="All Images",
                        Images=images
                    )
                
                if 'amenities' in data and isinstance(data['amenities'], list):
                    amenities = []
                    for amenity in data['amenities']:
                        if isinstance(amenity, str):
                            amenities.append(Ammenity(Title=amenity, Available=True))
                        elif isinstance(amenity, dict):
                            amenities.append(Ammenity(
                                Title=amenity.get('title', amenity.get('name', '')),
                                Available=amenity.get('available', True),
                                Subtitle=amenity.get('subtitle', '')
                            ))
                    if amenities:
                        listing_data.Ammenities = [AmmenitiesGroup(
                            Category="General",
                            Values=amenities
                        )]
            
            return listing_data
        except Exception as e:
            logger.error(f"Error parsing API data: {e}")
            return None

    def parse_html_data(self, html_content, url, property_id=None):
        try:
            domain = self.extract_domain(url)
            
            listing_data = PermitListingData(
                SourceKey=SourceKey(domain, property_id or "unknown"),
                ParseStatus=ParseStatus.Success,
                ListingCreated=datetime.now()
            )
            
            # Enhanced title extraction
            title_patterns = [
                r'<title[^>]*>([^<]+)</title>',
                r'<h1[^>]*>([^<]+)</h1>',
                r'<h2[^>]*>([^<]+)</h2>',
                r'property["\']?\s*:\s*["\']([^"\']+)["\']',
                r'name["\']?\s*:\s*["\']([^"\']+)["\']',
                r'title["\']?\s*:\s*["\']([^"\']+)["\']'
            ]
            
            for pattern in title_patterns:
                match = re.search(pattern, html_content, re.IGNORECASE)
                if match:
                    title = match.group(1).strip()
                    # Clean up HTML entities
                    title = title.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
                    listing_data.Title = title
                    break
            
            # Enhanced description extraction
            desc_patterns = [
                r'description["\']?\s*:\s*["\']([^"\']+)["\']',
                r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']+)["\']',
                r'<p[^>]*class[^>]*description[^>]*>([^<]+)</p>',
                r'<div[^>]*class[^>]*description[^>]*>([^<]+)</div>'
            ]
            
            for pattern in desc_patterns:
                match = re.search(pattern, html_content, re.IGNORECASE | re.DOTALL)
                if match:
                    desc = match.group(1).strip()
                    if len(desc) > 20:  # Only use substantial descriptions
                        listing_data.Description = desc
                        break
            
            # Enhanced address extraction
            address_patterns = [
                r'address["\']?\s*:\s*["\']([^"\']+)["\']',
                r'location["\']?\s*:\s*["\']([^"\']+)["\']',
                r'<[^>]*class[^>]*address[^>]*>([^<]+)</[^>]*>',
                r'<[^>]*class[^>]*location[^>]*>([^<]+)</[^>]*>',
                r'<[^>]*itemprop=["\']address["\'][^>]*>([^<]+)</[^>]*>'
            ]
            
            for pattern in address_patterns:
                match = re.search(pattern, html_content, re.IGNORECASE)
                if match:
                    listing_data.FullAddress = match.group(1).strip()
                    break
            
            # Extract city and state from address or separate patterns
            if listing_data.FullAddress:
                city_state_match = re.search(r'([^,]+),\s*([A-Z]{2})', listing_data.FullAddress)
                if city_state_match:
                    listing_data.City = city_state_match.group(1).strip()
                    listing_data.StateCode = city_state_match.group(2).strip()
            
            # Try to extract city and state separately if not found in address
            if not listing_data.City:
                city_patterns = [
                    r'city["\']?\s*:\s*["\']([^"\']+)["\']',
                    r'<[^>]*class[^>]*city[^>]*>([^<]+)</[^>]*>',
                    r'<[^>]*itemprop=["\']addressLocality["\'][^>]*>([^<]+)</[^>]*>'
                ]
                for pattern in city_patterns:
                    match = re.search(pattern, html_content, re.IGNORECASE)
                    if match:
                        listing_data.City = match.group(1).strip()
                        break
            
            if not listing_data.StateCode:
                state_patterns = [
                    r'state["\']?\s*:\s*["\']([A-Z]{2})["\']',
                    r'<[^>]*class[^>]*state[^>]*>([A-Z]{2})</[^>]*>',
                    r'<[^>]*itemprop=["\']addressRegion["\'][^>]*>([A-Z]{2})</[^>]*>'
                ]
                for pattern in state_patterns:
                    match = re.search(pattern, html_content, re.IGNORECASE)
                    if match:
                        listing_data.StateCode = match.group(1).strip()
                        break
            
            # Enhanced property details extraction with Lodgix-specific patterns
            property_patterns = {
                'sleeps': [
                    # Lodgix-specific patterns
                    r'guests["\']?\s*:\s*(\d+)', r'sleeps["\']?\s*:\s*(\d+)', r'max.*occupancy["\']?\s*:\s*(\d+)',
                    r'capacity["\']?\s*:\s*(\d+)', r'occupancy["\']?\s*:\s*(\d+)',
                    # HTML patterns
                    r'<[^>]*class[^>]*(?:guest|sleep|occupancy)[^>]*>(\d+)<',
                    r'<[^>]*>(\d+)\s*guests?<', r'<[^>]*>(\d+)\s*sleeps?<', r'<[^>]*>(\d+)\s*people<',
                    # Text patterns
                    r'(\d+)\s*guests?', r'(\d+)\s*sleeps?', r'(\d+)\s*people', r'(\d+)\s*max',
                    # Lodgix data attributes
                    r'data-guests["\']?\s*=\s*["\'](\d+)["\']', r'data-sleeps["\']?\s*=\s*["\'](\d+)["\']'
                ],
                'bedrooms': [
                    r'bedrooms["\']?\s*:\s*(\d+)', r'bedroom["\']?\s*:\s*(\d+)',
                    r'<[^>]*class[^>]*bedroom[^>]*>(\d+)<', r'<[^>]*>(\d+)\s*bedrooms?<',
                    r'(\d+)\s*bedrooms?', r'(\d+)\s*bed', r'data-bedrooms["\']?\s*=\s*["\'](\d+)["\']'
                ],
                'bathrooms': [
                    r'bathrooms["\']?\s*:\s*([0-9.]+)', r'bathroom["\']?\s*:\s*([0-9.]+)',
                    r'<[^>]*class[^>]*bathroom[^>]*>([0-9.]+)<', r'<[^>]*>([0-9.]+)\s*bathrooms?<',
                    r'([0-9.]+)\s*bathrooms?', r'([0-9.]+)\s*bath', r'data-bathrooms["\']?\s*=\s*["\']([0-9.]+)["\']'
                ],
                'beds': [
                    r'beds["\']?\s*:\s*(\d+)', r'bed["\']?\s*:\s*(\d+)',
                    r'<[^>]*class[^>]*bed[^>]*>(\d+)<', r'<[^>]*>(\d+)\s*beds?<',
                    r'(\d+)\s*beds?', r'data-beds["\']?\s*=\s*["\'](\d+)["\']'
                ],
                'sqft': [
                    r'sqft["\']?\s*:\s*(\d+)', r'square.*feet["\']?\s*:\s*(\d+)', r'area["\']?\s*:\s*(\d+)',
                    r'<[^>]*class[^>]*(?:sqft|area|size)[^>]*>(\d+)<', r'<[^>]*>(\d+)\s*sq\.?\s*ft\.?<',
                    r'(\d+)\s*sq\.?\s*ft\.?', r'(\d+)\s*square\s*feet', r'data-sqft["\']?\s*=\s*["\'](\d+)["\']'
                ]
            }
            
            for field, patterns in property_patterns.items():
                for pattern in patterns:
                    match = re.search(pattern, html_content, re.IGNORECASE)
                    if match:
                        value = match.group(1)
                        try:
                            if field == 'sleeps':
                                val = int(value)
                                if 1 <= val <= 50:  # Reasonable range for guests
                                    listing_data.Sleeps = val
                            elif field == 'bedrooms':
                                val = int(value)
                                if 0 <= val <= 20:  # Reasonable range for bedrooms
                                    listing_data.Bedrooms = val
                            elif field == 'bathrooms':
                                val = float(value)
                                if 0 <= val <= 20:  # Reasonable range for bathrooms
                                    listing_data.Bathrooms = val
                            elif field == 'beds':
                                val = int(value)
                                if 1 <= val <= 50:  # Reasonable range for beds
                                    listing_data.Beds = val
                            elif field == 'sqft':
                                val = int(value)
                                if 100 <= val <= 50000:  # Reasonable range for square footage
                                    listing_data.SqFt = val
                        except (ValueError, TypeError):
                            continue
                        break
            
            # Enhanced property type extraction with validation
            property_type_patterns = [
                r'property.*type["\']?\s*:\s*["\']([^"\']+)["\']',
                r'type["\']?\s*:\s*["\']([^"\']+)["\']',
                r'<[^>]*class[^>]*property.*type[^>]*>([^<]+)</[^>]*>',
                r'<[^>]*class[^>]*listing.*type[^>]*>([^<]+)</[^>]*>',
                r'<[^>]*class[^>]*accommodation.*type[^>]*>([^<]+)</[^>]*>',
                r'<[^>]*class[^>]*rental.*type[^>]*>([^<]+)</[^>]*>'
            ]
            
            # Valid property types
            valid_property_types = [
                'house', 'apartment', 'condo', 'condominium', 'villa', 'cabin', 'cottage',
                'townhouse', 'townhome', 'studio', 'loft', 'penthouse', 'mansion',
                'chalet', 'bungalow', 'duplex', 'triplex', 'mobile home', 'trailer',
                'yacht', 'boat', 'castle', 'palace', 'farmhouse', 'ranch', 'lodge',
                'resort', 'hotel', 'motel', 'hostel', 'bed and breakfast', 'bnb',
                'glamping', 'tent', 'rv', 'camper', 'treehouse', 'igloo', 'cave',
                'beach house', 'lake house', 'mountain house', 'country house',
                'urban', 'downtown', 'suburban', 'rural', 'seaside', 'lakeside',
                'mountain', 'forest', 'desert', 'tropical', 'alpine', 'coastal'
            ]
            
            for pattern in property_type_patterns:
                match = re.search(pattern, html_content, re.IGNORECASE)
                if match:
                    prop_type = match.group(1).strip().lower()
                    # Validate property type
                    if any(valid_type in prop_type for valid_type in valid_property_types):
                        listing_data.PropertyType = match.group(1).strip()
                        break
            
            # If no specific property type found, try to infer from title/description
            if not listing_data.PropertyType:
                title_desc = (listing_data.Title or '') + ' ' + (listing_data.Description or '')
                title_desc_lower = title_desc.lower()
                
                for prop_type in valid_property_types:
                    if prop_type in title_desc_lower:
                        listing_data.PropertyType = prop_type.title()
                        break
            
            # Enhanced coordinates extraction
            lat_patterns = [
                r'latitude["\']?\s*:\s*([0-9.-]+)',
                r'lat["\']?\s*:\s*([0-9.-]+)',
                r'data-lat["\']?\s*=\s*["\']([0-9.-]+)["\']'
            ]
            lng_patterns = [
                r'longitude["\']?\s*:\s*([0-9.-]+)',
                r'lng["\']?\s*:\s*([0-9.-]+)',
                r'data-lng["\']?\s*=\s*["\']([0-9.-]+)["\']'
            ]
            
            lat_match = None
            lng_match = None
            
            for pattern in lat_patterns:
                lat_match = re.search(pattern, html_content, re.IGNORECASE)
                if lat_match:
                    break
            
            for pattern in lng_patterns:
                lng_match = re.search(pattern, html_content, re.IGNORECASE)
                if lng_match:
                    break
            
            if lat_match and lng_match:
                listing_data.LatLon = LatLong(
                    Latitude=float(lat_match.group(1)),
                    Longitude=float(lng_match.group(1))
                )
                listing_data.LocationAccuracy = LocationAccuracy.Specific
            
            # Enhanced image extraction with better filtering
            image_patterns = [
                r'<img[^>]*src=["\']([^"\']+)["\'][^>]*>',
                r'<img[^>]*data-src=["\']([^"\']+)["\'][^>]*>',
                r'<img[^>]*data-lazy-src=["\']([^"\']+)["\'][^>]*>',
                r'image["\']?\s*:\s*["\']([^"\']+)["\']',
                r'photo["\']?\s*:\s*["\']([^"\']+)["\']',
                r'background-image:\s*url\(["\']?([^"\']+)["\']?\)',
                r'data-src=["\']([^"\']+)["\']',
                r'data-lazy-src=["\']([^"\']+)["\']',
                r'data-original=["\']([^"\']+)["\']'
            ]
            
            images = []
            seen_urls = set()
            
            # Keywords that indicate property-related images
            property_image_keywords = [
                'property', 'listing', 'rental', 'accommodation', 'room', 'bedroom',
                'bathroom', 'kitchen', 'living', 'dining', 'exterior', 'interior',
                'view', 'balcony', 'patio', 'pool', 'garden', 'facade', 'entrance',
                'lobby', 'reception', 'amenity', 'facility', 'suite', 'apartment',
                'house', 'villa', 'cabin', 'cottage', 'condo', 'townhouse'
            ]
            
            # URLs to exclude (common non-property images)
            exclude_patterns = [
                'logo', 'icon', 'avatar', 'profile', 'social', 'facebook', 'twitter',
                'instagram', 'linkedin', 'youtube', 'pinterest', 'google', 'apple',
                'microsoft', 'amazon', 'paypal', 'stripe', 'visa', 'mastercard',
                'advertisement', 'ad-', 'banner', 'header', 'footer', 'nav',
                'menu', 'button', 'arrow', 'close', 'open', 'play', 'pause',
                'loading', 'spinner', 'error', '404', 'not-found', 'placeholder',
                'default', 'empty', 'blank', 'transparent', 'pixel', '1x1',
                'favicon', 'apple-touch', 'android-chrome', 'mstile'
            ]
            
            for pattern in image_patterns:
                matches = re.findall(pattern, html_content, re.IGNORECASE)
                for match in matches:
                    if match.startswith('http') and match not in seen_urls:
                        # Filter out small images and non-property images
                        should_exclude = False
                        
                        # Check for size indicators (small images)
                        if any(size in match for size in ['w_23', 'w_24', 'w_32', 'w_16', 'w_20', 'w_25', 'w_30']):
                            should_exclude = True
                        
                        # Check for excluded patterns
                        if any(exclude in match.lower() for exclude in exclude_patterns):
                            should_exclude = True
                        
                        # Check if it's likely a property image
                        is_property_image = any(keyword in match.lower() for keyword in property_image_keywords)
                        
                        # Include if it's a property image or if we don't have many images yet
                        if not should_exclude and (is_property_image or len(images) < 5):
                            # Try to extract alt text
                            alt_text = ""
                            alt_match = re.search(rf'<img[^>]*src=["\']?{re.escape(match)}["\']?[^>]*alt=["\']([^"\']*)["\'][^>]*>', html_content, re.IGNORECASE)
                            if alt_match:
                                alt_text = alt_match.group(1)
                            
                            images.append(ImageData(Url=match, AltText=alt_text))
                            seen_urls.add(match)
                            
                            if len(images) >= 25:  # Increased limit
                                break
                if len(images) >= 25:
                    break
            
            # Sort images by relevance (property-related first)
            def image_relevance(img_url):
                score = 0
                img_lower = img_url.lower()
                for keyword in property_image_keywords:
                    if keyword in img_lower:
                        score += 1
                return score
            
            images.sort(key=lambda x: image_relevance(x.Url), reverse=True)
            
            if images:
                listing_data.AllImages = ImageGroup(
                    CategoryName="Property Images",
                    Images=images
                )
                listing_data.ThumbnailImageUrl = images[0].Url
            
            # Enhanced amenities extraction - focus on real property amenities
            real_amenity_patterns = [
                # Common property amenity patterns
                r'<[^>]*class[^>]*(?:amenity|feature|facility)[^>]*>([^<]+)</[^>]*>',
                r'<[^>]*data-[^>]*(?:amenity|feature)[^>]*>([^<]+)</[^>]*>',
                r'<li[^>]*class[^>]*(?:amenity|feature|facility)[^>]*>([^<]+)</li>',
                r'<div[^>]*class[^>]*(?:amenity|feature|facility)[^>]*>([^<]+)</div>',
                r'<span[^>]*class[^>]*(?:amenity|feature|facility)[^>]*>([^<]+)</span>',
                # Text-based patterns
                r'(?:amenities?|features?|facilities?)[:]\s*([^<\n]+)',
                r'(?:includes?|offers?)[:]\s*([^<\n]+)',
                # List patterns
                r'<ul[^>]*class[^>]*(?:amenities|features|facilities)[^>]*>(.*?)</ul>',
                r'<ol[^>]*class[^>]*(?:amenities|features|facilities)[^>]*>(.*?)</ol>'
            ]
            
            amenities = []
            seen_amenities = set()
            
            # Real property amenities to look for
            property_amenities = [
                'wifi', 'internet', 'parking', 'pool', 'hot tub', 'spa', 'gym', 'fitness',
                'kitchen', 'refrigerator', 'microwave', 'dishwasher', 'stove', 'oven',
                'air conditioning', 'heating', 'fireplace', 'balcony', 'patio', 'garden',
                'laundry', 'washer', 'dryer', 'tv', 'television', 'cable', 'satellite',
                'pets allowed', 'pet friendly', 'smoking', 'non-smoking', 'elevator',
                'wheelchair accessible', 'accessible', 'security', 'safe', 'alarm',
                'concierge', 'doorman', 'front desk', 'lobby', 'rooftop', 'terrace',
                'beach access', 'ocean view', 'mountain view', 'city view', 'garden view',
                'breakfast', 'restaurant', 'bar', 'lounge', 'business center',
                'meeting room', 'conference room', 'event space', 'wedding',
                'sports', 'tennis', 'golf', 'basketball', 'volleyball', 'soccer',
                'bike rental', 'car rental', 'airport shuttle', 'transportation',
                'cleaning service', 'housekeeping', 'maid service', 'room service',
                'babysitting', 'childcare', 'kids club', 'playground', 'game room',
                'library', 'study room', 'office', 'workspace', 'desk', 'chair'
            ]
            
            for pattern in real_amenity_patterns:
                matches = re.findall(pattern, html_content, re.IGNORECASE | re.DOTALL)
                for match in matches:
                    if isinstance(match, str):
                        # Clean up HTML tags
                        clean_text = re.sub(r'<[^>]+>', ' ', match)
                        clean_text = re.sub(r'\s+', ' ', clean_text).strip()
                        
                        # Split by common separators
                        amenity_list = re.split(r'[,;|•\n]', clean_text)
                        for amenity in amenity_list:
                            amenity = amenity.strip().strip('"\'')
                            if amenity and len(amenity) > 2:
                                # Check if it's a real property amenity
                                amenity_lower = amenity.lower()
                                if any(prop_amenity in amenity_lower for prop_amenity in property_amenities):
                                    if amenity not in seen_amenities:
                                        amenities.append(Ammenity(Title=amenity, Available=True))
                                        seen_amenities.add(amenity)
            
            # Also look for specific amenity keywords in the content
            for amenity_keyword in property_amenities:
                pattern = rf'\b{re.escape(amenity_keyword)}\b'
                if re.search(pattern, html_content, re.IGNORECASE):
                    if amenity_keyword.title() not in seen_amenities:
                        amenities.append(Ammenity(Title=amenity_keyword.title(), Available=True))
                        seen_amenities.add(amenity_keyword.title())
            
            if amenities:
                # Group amenities by category
                amenity_categories = {
                    'Kitchen & Dining': [],
                    'Outdoor & Recreation': [],
                    'Technology & Entertainment': [],
                    'Comfort & Convenience': [],
                    'Safety & Security': [],
                    'Services & Amenities': []
                }
                
                for amenity in amenities:
                    title_lower = amenity.Title.lower()
                    if any(word in title_lower for word in ['kitchen', 'dining', 'refrigerator', 'microwave', 'dishwasher', 'stove', 'oven']):
                        amenity_categories['Kitchen & Dining'].append(amenity)
                    elif any(word in title_lower for word in ['pool', 'hot tub', 'spa', 'gym', 'fitness', 'balcony', 'patio', 'garden', 'beach', 'ocean', 'mountain']):
                        amenity_categories['Outdoor & Recreation'].append(amenity)
                    elif any(word in title_lower for word in ['wifi', 'internet', 'tv', 'television', 'cable', 'satellite']):
                        amenity_categories['Technology & Entertainment'].append(amenity)
                    elif any(word in title_lower for word in ['air conditioning', 'heating', 'fireplace', 'laundry', 'washer', 'dryer', 'elevator']):
                        amenity_categories['Comfort & Convenience'].append(amenity)
                    elif any(word in title_lower for word in ['security', 'safe', 'alarm', 'accessible', 'wheelchair']):
                        amenity_categories['Safety & Security'].append(amenity)
                    else:
                        amenity_categories['Services & Amenities'].append(amenity)
                
                # Create amenity groups
                amenity_groups = []
                for category, amenity_list in amenity_categories.items():
                    if amenity_list:
                        amenity_groups.append(AmmenitiesGroup(
                            Category=category,
                            Values=amenity_list
                        ))
                
                listing_data.Ammenities = amenity_groups
            
            # Enhanced ratings extraction
            rating_patterns = [
                r'rating["\']?\s*:\s*([0-9.]+)',
                r'average.*rating["\']?\s*:\s*([0-9.]+)',
                r'<[^>]*class[^>]*rating[^>]*>([0-9.]+)</[^>]*>'
            ]
            
            for pattern in rating_patterns:
                match = re.search(pattern, html_content, re.IGNORECASE)
                if match:
                    listing_data.AverageRating = float(match.group(1))
                    break
            
            # Enhanced review count extraction
            review_patterns = [
                r'reviews["\']?\s*:\s*(\d+)',
                r'review.*count["\']?\s*:\s*(\d+)',
                r'<[^>]*class[^>]*review.*count[^>]*>(\d+)</[^>]*>'
            ]
            
            for pattern in review_patterns:
                match = re.search(pattern, html_content, re.IGNORECASE)
                if match:
                    listing_data.NumRatings = int(match.group(1))
                    break
            
            # Final data validation and cleaning
            self.validate_and_clean_data(listing_data)
            
            return listing_data
        except Exception as e:
            logger.error(f"Error parsing HTML data: {e}")
            return None

    def validate_and_clean_data(self, listing_data):
        """Validate and clean extracted data to ensure quality"""
        try:
            # Clean title
            if listing_data.Title:
                listing_data.Title = listing_data.Title.strip()
                # Remove common website suffixes
                title_suffixes = [' - home', ' - welcome', ' - site', ' | home', ' | welcome']
                for suffix in title_suffixes:
                    if listing_data.Title.lower().endswith(suffix.lower()):
                        listing_data.Title = listing_data.Title[:-len(suffix)].strip()
            
            # Clean description
            if listing_data.Description:
                listing_data.Description = listing_data.Description.strip()
                # Remove HTML entities
                listing_data.Description = listing_data.Description.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
            
            # Clean address
            if listing_data.FullAddress:
                listing_data.FullAddress = listing_data.FullAddress.strip()
            
            # Validate coordinates
            if listing_data.LatLon:
                lat, lng = listing_data.LatLon.Latitude, listing_data.LatLon.Longitude
                # Check if coordinates are within reasonable bounds
                if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
                    listing_data.LatLon = None
                    listing_data.LocationAccuracy = LocationAccuracy.Unknown
            
            # Clean property type
            if listing_data.PropertyType:
                listing_data.PropertyType = listing_data.PropertyType.strip().title()
            
            # Validate numeric fields
            if listing_data.Sleeps and listing_data.Sleeps < 1:
                listing_data.Sleeps = None
            if listing_data.Bedrooms and listing_data.Bedrooms < 0:
                listing_data.Bedrooms = None
            if listing_data.Bathrooms and listing_data.Bathrooms < 0:
                listing_data.Bathrooms = None
            if listing_data.Beds and listing_data.Beds < 1:
                listing_data.Beds = None
            if listing_data.SqFt and listing_data.SqFt < 100:
                listing_data.SqFt = None
            
            # Clean and validate rating
            if listing_data.AverageRating:
                if not (0 <= listing_data.AverageRating <= 5):
                    listing_data.AverageRating = None
            if listing_data.NumRatings and listing_data.NumRatings < 0:
                listing_data.NumRatings = None
            
            # Clean images
            if listing_data.AllImages and listing_data.AllImages.Images:
                # Remove duplicate images
                seen_urls = set()
                unique_images = []
                for img in listing_data.AllImages.Images:
                    if img.Url not in seen_urls:
                        unique_images.append(img)
                        seen_urls.add(img.Url)
                listing_data.AllImages.Images = unique_images
                
                # Update thumbnail if needed
                if not listing_data.ThumbnailImageUrl and unique_images:
                    listing_data.ThumbnailImageUrl = unique_images[0].Url
            
            # Clean amenities
            if listing_data.Ammenities:
                for group in listing_data.Ammenities:
                    if group.Values:
                        # Remove duplicates and clean titles
                        seen_titles = set()
                        unique_amenities = []
                        for amenity in group.Values:
                            if amenity.Title and amenity.Title.strip():
                                clean_title = amenity.Title.strip()
                                if clean_title not in seen_titles and len(clean_title) > 2:
                                    amenity.Title = clean_title
                                    unique_amenities.append(amenity)
                                    seen_titles.add(clean_title)
                        group.Values = unique_amenities
                
                # Remove empty groups
                listing_data.Ammenities = [group for group in listing_data.Ammenities if group.Values]
            
        except Exception as e:
            logger.error(f"Error validating data: {e}")

    def scrape_property(self, url, property_id=None):
        try:
            result = self.scrape_via_api(url, property_id)
            if result and result.ParseStatus == ParseStatus.Success:
                return result
            
            result = self.scrape_via_selenium(url, property_id)
            if result and result.ParseStatus == ParseStatus.Success:
                return result
            
            return PermitListingData(
                SourceKey=SourceKey(self.extract_domain(url), property_id or "unknown"),
                ParseStatus=ParseStatus.Error,
                ListingCreated=datetime.now()
            )
        except Exception as e:
            logger.error(f"Scraping failed for {url}: {e}")
            return PermitListingData(
                SourceKey=SourceKey(self.extract_domain(url), property_id or "unknown"),
                ParseStatus=ParseStatus.Error,
                ListingCreated=datetime.now()
            )

    def __del__(self):
        if self.driver:
            self.driver.quit()

def to_json_str(obj, *, indent: int = 2) -> str:
    def _dc_to_dict(obj):
        if is_dataclass(obj):
            out = {}
            for f in fields(obj):
                val = getattr(obj, f.name)
                out[f.name] = _dc_to_dict(val)
            return out
        if isinstance(obj, Enum):
            return obj.name
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, list):
            return [_dc_to_dict(v) for v in obj]
        if isinstance(obj, dict):
            return {k: _dc_to_dict(v) for k, v in obj.items()}
        return obj
    
    return json.dumps(_dc_to_dict(obj), ensure_ascii=False, indent=indent)

scraper = LodgixScraper()
scraping_progress = {}
scraping_results = {}

@app.route('/')
def index():
    return send_file('static/index.html')

@app.route('/results')
def results():
    return send_file('static/results.html')

@app.route('/api/scrape', methods=['POST'])
def start_scraping():
    data = request.get_json()
    urls = data.get('urls', [])
    
    if not urls:
        return jsonify({'error': 'No URLs provided'}), 400
    
    task_id = f"task_{int(time.time())}"
    scraping_progress[task_id] = {
        'status': 'running',
        'total': len(urls),
        'completed': 0,
        'results': []
    }
    
    def run_scraping():
        try:
            for i, url in enumerate(urls):
                if task_id not in scraping_progress:
                    break
                
                result = scraper.scrape_property(url)
                result_json = json.loads(to_json_str(result))
                
                scraping_progress[task_id]['results'].append({
                    'url': url,
                    'result': result_json,
                    'timestamp': datetime.now().isoformat()
                })
                
                scraping_progress[task_id]['completed'] = i + 1
                time.sleep(1)
            
            scraping_progress[task_id]['status'] = 'completed'
            scraping_results[task_id] = scraping_progress[task_id]['results']
        except Exception as e:
            scraping_progress[task_id]['status'] = 'error'
            scraping_progress[task_id]['error'] = str(e)
    
    thread = threading.Thread(target=run_scraping)
    thread.start()
    
    return jsonify({'task_id': task_id})

@app.route('/api/progress/<task_id>')
def get_progress(task_id):
    if task_id not in scraping_progress:
        return jsonify({'error': 'Task not found'}), 404
    
    return jsonify(scraping_progress[task_id])

@app.route('/api/results/<task_id>')
def get_results(task_id):
    if task_id not in scraping_results:
        return jsonify({'error': 'Results not found'}), 404
    
    return jsonify(scraping_results[task_id])

@app.route('/api/download/<task_id>')
def download_results(task_id):
    if task_id not in scraping_results:
        return jsonify({'error': 'Results not found'}), 404
    
    results = scraping_results[task_id]
    filename = f"lodgix_scraping_results_{task_id}.json"
    
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    return send_file(filename, as_attachment=True, download_name=filename)

@app.route('/api/sites', methods=['GET'])
def get_sample_sites():
    sample_sites = [
        "https://13acrestribe.com",
        "https://acadiacornerstonerealestate.com",
        "https://agreatstay.com",
        "https://allseasons3a.com",
        "https://alohanarentals.com",
        "https://alvacationrentals.com",
        "https://beachhouserentals4u.com",
        "https://beachycations.com",
        "https://blackbearvacationrentals.com",
        "https://bolivarescapes.com"
    ]
    return jsonify(sample_sites)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)
