#!/usr/bin/env python3

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app import LodgixScraper, to_json_str
import json

def test_scraper():
    print("Testing Lodgix Universal Scraper...")
    print("=" * 50)
    
    scraper = LodgixScraper()
    
    test_urls = [
        "https://13acrestribe.com",
        "https://agreatstay.com",
        "https://alohanarentals.com"
    ]
    
    results = []
    
    for i, url in enumerate(test_urls, 1):
        print(f"\nTesting URL {i}/{len(test_urls)}: {url}")
        print("-" * 30)
        
        try:
            result = scraper.scrape_property(url)
            
            print(f"Status: {result.ParseStatus.value}")
            print(f"Title: {result.Title or 'N/A'}")
            print(f"Address: {result.FullAddress or 'N/A'}")
            print(f"City: {result.City or 'N/A'}")
            print(f"State: {result.StateCode or 'N/A'}")
            print(f"Sleeps: {result.Sleeps or 'N/A'}")
            print(f"Bedrooms: {result.Bedrooms or 'N/A'}")
            print(f"Bathrooms: {result.Bathrooms or 'N/A'}")
            
            if result.LatLon:
                print(f"Coordinates: {result.LatLon.Latitude}, {result.LatLon.Longitude}")
            
            if result.ThumbnailImageUrl:
                print(f"Thumbnail: {result.ThumbnailImageUrl[:50]}...")
            
            results.append({
                'url': url,
                'status': result.ParseStatus.value,
                'title': result.Title,
                'address': result.FullAddress,
                'city': result.City,
                'state': result.StateCode,
                'sleeps': result.Sleeps,
                'bedrooms': result.Bedrooms,
                'bathrooms': result.Bathrooms,
                'has_coordinates': result.LatLon is not None,
                'has_images': len(result.AllImages.Images) > 0
            })
            
        except Exception as e:
            print(f"Error: {str(e)}")
            results.append({
                'url': url,
                'status': 'Error',
                'error': str(e)
            })
    
    print("\n" + "=" * 50)
    print("SUMMARY")
    print("=" * 50)
    
    successful = sum(1 for r in results if r.get('status') == 'Success')
    total = len(results)
    
    print(f"Total URLs tested: {total}")
    print(f"Successful extractions: {successful}")
    print(f"Success rate: {(successful/total)*100:.1f}%")
    
    print("\nDetailed Results:")
    for result in results:
        print(f"- {result['url']}: {result['status']}")
        if result.get('title'):
            print(f"  Title: {result['title']}")
        if result.get('address'):
            print(f"  Address: {result['address']}")
        if result.get('error'):
            print(f"  Error: {result['error']}")
    
    print(f"\nTest completed. Results saved to test_results.json")
    
    with open('test_results.json', 'w') as f:
        json.dump(results, f, indent=2)

if __name__ == "__main__":
    test_scraper()
