import requests
from bs4 import BeautifulSoup
import os
import csv
import base64
from requests.adapters import HTTPAdapter
from urllib3.util.ssl_ import create_urllib3_context
from urllib3.poolmanager import PoolManager
import ssl
from typing import List, Tuple, Dict


class CustomAdapter(HTTPAdapter):
    """Custom HTTP Adapter to handle legacy SSL connections"""

    def init_poolmanager(self, connections, maxsize, block=False):
        ctx = create_urllib3_context()
        ctx.options |= 0x4  # ssl.OP_LEGACY_SERVER_CONNECT
        self.poolmanager = PoolManager(
            num_pools=connections, maxsize=maxsize, block=block, ssl_context=ctx
        )


class CeoScraper:
    def __init__(self, base_url: str):
        """
        Initialize the scraper with base URL and setup session
        """
        self.base_url = base_url.rstrip("/")
        self.roll_url = f"{self.base_url}/roll_dist"
        self.session = requests.Session()
        self.adapter = CustomAdapter()
        self.session.mount("https://", self.adapter)

        # Create data directory if it doesn't exist
        os.makedirs("data", exist_ok=True)

    def download_file(self, url: str, destination: str) -> bool:
        """
        Download a file from the given URL and save it to the specified destination.
        """
        try:
            response = self.session.get(url, stream=True)
            response.raise_for_status()

            with open(destination, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            return True
        except Exception as e:
            print(f"Error downloading file: {e}")
            return False

    def scrape_page(self, url: str) -> BeautifulSoup:
        """
        Scrape a webpage and return the BeautifulSoup object
        """
        try:
            response = self.session.get(url)
            response.raise_for_status()
            return BeautifulSoup(response.text, "html.parser")
        except Exception as e:
            print(f"Error scraping website: {e}")
            return None

    def parse_links(
        self, soup: BeautifulSoup, base_url: str
    ) -> List[Tuple[str, str, str]]:
        """
        Generic parser for extracting links from TD blocks.
        Returns a list of tuples containing (number, name, full_url)
        """
        if not soup:
            return []

        data = []
        td_elements = soup.find_all("td")

        for td in td_elements:
            link = td.find("a", href=lambda x: x and x.count("\\") == 2)
            if link:
                href = link.get("href")
                name = link.get_text(strip=True)
                parts = [p for p in href.split("\\") if p]
                if len(parts) == 2:
                    path_prefix, number = parts
                    full_url = f"{base_url}/{path_prefix}/{number}"
                    data.append((number, name, full_url))

        # Sort by number
        data.sort(key=lambda x: int(x[0]))
        return data

    def parse_roll_home(self, soup: BeautifulSoup) -> List[Tuple[str, str, str]]:
        """
        Parse the roll home page and extract all TD blocks with district links.
        Returns a list of tuples containing (number, district, full_url)
        """
        return self.parse_links(soup, self.base_url)

    def save_to_csv(
        self, data: List[Tuple[str, str, str]], filename: str = "file.csv"
    ) -> str:
        """
        Save the extracted data to a CSV file
        Returns the path to the created CSV file
        """
        csv_path = os.path.join("data", filename)
        with open(csv_path, "w", newline="") as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(["no", "district", "url"])
            writer.writerows(data)

        print(f"\nCSV file created at: {csv_path}")
        print(f"Total districts found: {len(data)}")
        return csv_path

    def construct_pdf_url(self, ac_id: str, pdf_name: str) -> str:
        """
        Construct the PDF URL with base64 encoded key
        """
        encoded_key = base64.b64encode(pdf_name.encode()).decode()
        return f"{self.base_url}/RollPDF/GetDraft?acId={ac_id}&key={encoded_key}"

    def parse_polling_station_details(
        self, soup: BeautifulSoup
    ) -> List[Tuple[str, str, str]]:
        """
        Parse polling station details from the table
        Returns list of tuples containing (part_no, location, pdf_url)
        """
        details = []
        # Find all table rows
        rows = soup.find_all("tr")

        for row in rows:
            # Get all cells in the row
            cells = row.find_all("td")
            if len(cells) >= 3:  # Ensure row has at least 3 cells
                part_no = cells[0].get_text(strip=True)
                location = cells[1].get_text(strip=True)

                # Find the onclick attribute with the PDF details
                pdf_link = cells[2].find("a")
                if pdf_link and "onclick" in pdf_link.attrs:
                    onclick = pdf_link["onclick"]
                    # Extract values from onclick="openWithImageCaptcha('138', 'AC138PART002.pdf')"
                    if "openWithImageCaptcha" in onclick:
                        # Extract AC ID and PDF name from the onclick string
                        import re

                        matches = re.findall(r"'([^']*)'", onclick)
                        if len(matches) >= 2:
                            ac_id = matches[0]
                            pdf_name = matches[1]
                            pdf_url = self.construct_pdf_url(ac_id, pdf_name)
                            details.append((part_no, location, pdf_url))

        return details

    def process_districts(
        self, csv_filename: str = "district_rolls.csv"
    ) -> List[Tuple[str, str, str, str]]:
        """
        Load district data from CSV and process each district to get polling stations.
        Returns list of tuples containing (district_no, district_name, ps_no, ps_name, ps_url)
        Args:
            csv_filename: Name of the CSV file containing district data
        """
        csv_file_path = os.path.join("data", csv_filename)
        all_polling_stations = []

        try:
            with open(csv_file_path, "r") as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    district_no = row["no"]
                    district_name = row["district"]
                    district_url = row["url"]

                    print(f"\nProcessing District {district_no}: {district_name}")
                    print("-" * 50)

                    # Fetch and process district page
                    district_soup = self.scrape_page(district_url)
                    if district_soup:
                        # Parse polling stations using the same link extraction logic
                        polling_stations = self.parse_links(
                            district_soup, self.base_url
                        )

                        # Add district information to polling stations
                        for ps_no, ps_name, ps_url in polling_stations:
                            all_polling_stations.append(
                                (district_no, district_name, ps_no, ps_name, ps_url)
                            )

                        print(
                            f"Found {len(polling_stations)} polling stations in {district_name}"
                        )

            print(f"\nTotal polling stations found: {len(all_polling_stations)}")
            return all_polling_stations

        except FileNotFoundError:
            print(f"Error: District CSV file not found at {csv_file_path}")
            return []
        except Exception as e:
            print(f"Error processing districts: {e}")
            return []

    def process_polling_stations(
        self,
        polling_stations: List[Tuple[str, str, str, str, str]],
        output_filename: str = "all_polling_stations.csv",
    ) -> None:
        """
        Process each polling station to get part numbers and locations.
        Saves all details to a CSV file.
        """
        output_path = os.path.join("data", output_filename)
        all_parts_count = 0

        try:
            # Create/overwrite the output CSV file
            with open(output_path, "w", newline="") as csvfile:
                writer = csv.writer(csvfile)
                writer.writerow(
                    [
                        "district_no",
                        "district_name",
                        "ps_no",
                        "ps_name",
                        "ps_url",
                        "part_no",
                        "location",
                        "pdf_url",
                    ]
                )

                # Process each polling station
                for (
                    district_no,
                    district_name,
                    ps_no,
                    ps_name,
                    ps_url,
                ) in polling_stations:
                    print(f"Processing polling station {ps_no} in {district_name}")

                    # Fetch and process polling station page
                    ps_soup = self.scrape_page(ps_url)
                    if ps_soup:
                        # Parse polling station details
                        station_details = self.parse_polling_station_details(ps_soup)

                        # Write details to CSV
                        for part_no, location, pdf_url in station_details:
                            writer.writerow(
                                [
                                    district_no,
                                    district_name,
                                    ps_no,
                                    ps_name,
                                    ps_url,
                                    part_no,
                                    location,
                                    pdf_url,
                                ]
                            )

                        all_parts_count += len(station_details)

            print(f"\nTotal parts found: {all_parts_count}")
            print(f"Data saved to: {output_path}")

        except Exception as e:
            print(f"Error processing polling stations: {e}")


if __name__ == "__main__":
    # West Bengal CEO website URL
    base_url = "https://ceowestbengal.wb.gov.in/"

    # Initialize scraper
    scraper = CeoScraper(base_url)

    # Scrape and parse the roll home page
    roll_soup = scraper.scrape_page(scraper.roll_url)
    if roll_soup:
        # Extract district data
        roll_data = scraper.parse_roll_home(roll_soup)
        # Save to CSV
        scraper.save_to_csv(roll_data, "district_rolls.csv")

    # Get all polling stations
    polling_stations = scraper.process_districts()

    # Process polling stations to get parts
    if polling_stations:
        scraper.process_polling_stations(polling_stations)
