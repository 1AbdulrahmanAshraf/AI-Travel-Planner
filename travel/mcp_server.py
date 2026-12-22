"""Start with python -m travel.mcp_server. STDIO transport, read-only tools."""
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from typing import Annotated
from .schemas import City, Attraction, Hotel, Transport
from . import data

mcp=FastMCP("travel-data")

@mcp.tool()
def search_attractions(destination:City, interests:list[str], max_ticket:Annotated[int,Field(ge=0)]=100000) -> list[Attraction]:
    """Find demo attractions sorted by matching interest tags; tickets are EGP per person."""
    return data.attractions(destination,interests,max_ticket)

@mcp.tool()
def search_hotels(destination:City,max_nightly:Annotated[int,Field(ge=0)]=100000) -> list[Hotel]:
    """Find synthetic accommodation options; nightly price is per room and capacity is people per room."""
    return data.hotels(destination,max_nightly)

@mcp.tool()
def estimate_transport(from_zone: Annotated[str,Field(min_length=1)],to_zone: Annotated[str,Field(min_length=1)]) -> Transport:
    """Estimate zone-to-zone travel time and cost per person from demo assumptions."""
    return data.transport(from_zone,to_zone)

if __name__=="__main__":
    mcp.run(transport="stdio")
