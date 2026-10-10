# data

## File Structure

[input](./input): contains the data scrapped from wikipedia. obtained via [scrapers](../scripts/scrapers/). used in M1

[figures](./figures): contains the plots for eda (exploratory data analysis) in M1

[raw](./raw): raw json cached from wikipedia/wikidata, and the GeoNames dumps in [raw/geonames](./raw/geonames). Each cached response stores when it was downloaded (`_retrieved`). (M1)

`battles.jsonl`: one document per battle (Wikipedia + Wikidata), built by [collect.py](../scripts/collect.py). (M1)

`excluded.jsonl`: articles from the input lists that are not battles (fictional, cancelled, a date, a war, ...), with the reason. (M1)

`locations.jsonl`: one document per battle location (Wikipedia + Wikidata + GeoNames), with the battles fought there. Built by [scriptLocations.py](../scripts/scrapers/scriptLocations.py). (M1)

`commanders.jsonl`: one document per commander (Wikipedia + Wikidata), with the battles they fought. Built by [scriptCommanders.py](../scripts/scrapers/scriptCommanders.py). (M1)
