**Project Data Visualization**

**Dataset link**: [https\://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle/downloads](https://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle/downloads)

* xlsx version: [https\://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle/resource/300228-35-accidentes-trafico-detalle](https://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle/resource/300228-35-accidentes-trafico-detalle)  
* csv version: [https\://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle/resource/300228-34-accidentes-trafico-detalle](https://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle/resource/300228-34-accidentes-trafico-detalle)

Context of the dataset: [https\://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle](https://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle) 

**Dataset name:** Accidentes de tráfico 2026  
**Important: Persons involved in an accident**

**Final questions**

1. **When and where do accidents cluster, and does the pattern change with accident type or alcohol use?**

   1. Idioms: Choropleth map by district (hexbins/points when zoomed in), linked to a heatmap of hour × day of the week.

   2. Interaction: Clicking a district selects it and filters the heatmap and the Q2 lines; selecting heatmap cells (click or box) filters the map; shared filters for accident type, alcohol and period; zoom (the automatic layer switches from districts to 300 m hexagons and then to individual accidents); map colour metric (accidents, accidents per km², % serious or fatal).

2. **How have the number and severity of accidents evolved from January to July 2026, and do trends differ by accident type or for vulnerable road users?**

   1. Idiom: Line chart of weekly accidents, one line per accident group, severity level or vulnerable-user condition (with / without a vulnerable road user).

   2. Interaction: Choose the series (accident type, severity or vulnerable user), toggle between count and %, select which series to show, include or exclude the incomplete weeks, brush a date range to filter the Q1 and Q3 views. Holy Week and July (provisional data) are marked.

3. **Is there a relationship between the accident profile (share of vulnerable users, alcohol-positive drivers, average number of people per accident) and how severe accidents are, and does it hold across districts, hours of the day and accident types?**

   1. Idiom: bubble scatterplot, one point per district, hour of day or accident type; size \= number of accidents; trend line with Spearman’s ρ.

   2. Interaction: choose the X and Y variables and the aggregation unit; minimum number of accidents per bubble; hover for details; when the unit is district, clicking a bubble highlights that district on the map. Uses the period and accident-type filters, not the alcohol filter (alcohol is an X variable).

      1. X-axis: % of vulnerable users, % of drivers positive for alcohol (over drivers with a known result), or people per accident.
      2. Y-axis: % of serious or fatal accidents (at least one person hospitalised > 24 h or killed), or % of injured people who were seriously injured or killed.
      3. Size: number of accidents.
