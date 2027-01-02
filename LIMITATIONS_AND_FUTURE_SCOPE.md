# Limitations and future scope

## Limitations today

**The people**

- The households chose the changing price. Comparing each with its own year before removes fixed differences between households, but it does not prove cause, and nothing here says how other households would respond.
- Households joined through 2012, so the year before the prices is not a steady group.
- The trial is one city, one year and the prices of that time.

**The data**

- The data does not state its time zone. The test of how readings line up with price labels came out unresolved, and the alignment I use was chosen from 2013 data, which can only make the response look somewhat larger. The main price results are shown under four alignments.
- In the household-by-day table, two half-hours a year per household, one at each clock change, are looked up under the wrong clock time. It is 2 in 17,520 and I have not rerun the hours of steps behind the results to fix it.
- There is nothing about income, home size, heating or appliances, so I cannot say which kinds of household responded or whether choosing by use would favour some over others.
- Missing readings are not filled in.

**The method**

- Total use fell by less than the gap between the groups moves by itself within 2012.
- The split of the saving into habits and tariff failed its 2012 check.
- I looked at several outcomes, four ways of lining up the price labels and several rules and models. The intervals are not widened for making that many comparisons.
- The model inputs cover one autumn, October to December 2012.
- The group means in the first comparison are weighted by readings, not by households. The two ratios differ by at most 0.003.
- Weather is not in the model. Date effects remove what all households share, not how differently homes react to cold.

**Running it**

- The large steps run close to the memory limit of a small Docker machine. A second ingest run logged out-of-memory errors that Spark recovered from.
- Only one month of the main table has been rebuilt independently with pandas.
- The checks in `.github/workflows` last ran on GitHub at milestone 2. The type, licence, package, demo and code scan checks added since have run only on my machine, or not at all for the code scan.
- The demo takes about half an hour on my laptop.
- Nobody outside the project has read the report pages yet, so I do not know whether a reader who is new to it gets the answer from page 1.
- The Power BI report and the full run on the real data have been done on one machine. The app is not hosted.
- One known security hole is left in pillow, a package that Streamlit installs (CVE-2026-137940), with no fixed release yet; see [docs/hosting.md](docs/hosting.md).

## Future scope

**Data I would need**

- The time zone and stamping convention of the readings, from the publisher. It would settle the alignment.
- Details of the households: size, income, heating, appliances. They are not in the files I used, and I do not know of a public source that links them to these meters.
- Weather records for London at short intervals, from a public weather service, to separate weather from price.
- A trial that assigns the price at random or makes it the default, to say what the prices do to people who did not ask for them.

**Work I could not do, and why**

- Use a full year before the prices as model inputs: most households had not joined for all of 2012.
- Follow where use went in the hours around a High period: the study measures High, Low and Normal times, not the path between them.
- Estimate how strongly use reacts to the size of a price change: there are only three prices, set a day ahead.
- Check the findings on another city or year: I have no second data set with prices like these.
